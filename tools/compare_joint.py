"""Replay the registered stop-choice comparison, or summarise its public CSV."""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]
ARMS = ('joint_base', 'joint_final', 'raftaar')
DAYS = ('2026-10-26', '2026-10-28', '2026-10-30', '2026-10-31', '2026-12-03')


def score_one(row, arm, visits, stop, check):
    from score_heldout_journeys import epoch, follow
    record = {k: row[k] for k in ('id', 'kind', 'origin', 'destination', 'depart', 'band')}
    record.update(arm=arm, sample='development' if row['depart'].startswith(DAYS[0]) else 'test',
                  plan='', instructions='', walk_s='', prediction='', pickup_prediction_s='',
                  status='no_bus_plan', actual_lines='', pickup_lo='', pickup_hi='', pickup_error_s='',
                  finish_lo='', finish_hi='', finish_error_s='', used_other_exit='')
    if not row['journeys'] or not row['journeys'][0]['legs']:
        return record
    j = row['journeys'][0]
    legs = j['legs']
    start = epoch(row['depart'])
    if arm == 'raftaar':
        bus = next(l for l in row['native']['options'][0]['legs'] if l['mode'] == 'bus')
        pickup = j['access_walk_seconds'] + round(bus['wait_min'] * 60)
    else:
        pickup = epoch(legs[0]['departure']) - start
    instructions = [{k: l[k] for k in ('board', 'alight', 'route_id', 'boarding_routes',
                                        'exit_by_route') if k in l} for l in legs]
    for leg in instructions:
        leg['boarding_routes'] = [{k: r[k] for k in ('route_id', 'board_by_for_connection') if k in r}
                                  for r in leg.get('boarding_routes', [])]
    hit = follow(j, visits, start, min(start + 14400, stop), check, 90)
    record.update(plan=' / '.join(f"{l['board_name']} - {l['route']} - {l['alight_name']}" for l in legs),
                  instructions=json.dumps(instructions, sort_keys=True, separators=(',', ':')),
                  walk_s=j['walk_seconds'], prediction=j['arrival'], pickup_prediction_s=pickup,
                  status=hit['status'])
    traced = []
    for i, seen in enumerate(hit['legs']):
        if i == len(hit['legs'])-1 and hit['status'] not in (
                'complete', 'same_bus_exit_unobserved', 'bus_returned_to_boarding_stop_before_exit'):
            break
        rid = str(seen['route_id'])
        deadlines = {str(r['route_id']): epoch(r['board_by_for_connection'])
                     for r in legs[i].get('boarding_routes', []) if r.get('board_by_for_connection')}
        if rid in deadlines and seen['board_upper'] > deadlines[rid]:
            record['status'] = 'connection_deadline_not_verified'
            break
        traced.append(rid)
        record['actual_lines'] = '/'.join(traced)
        if not i:
            lo, hi = seen['board_lower']-start, seen['board_upper']-start
            record.update(pickup_lo=lo, pickup_hi=hi, pickup_error_s=pickup-(lo+hi)/2)
        if i == len(legs)-1:
            record['used_other_exit'] = int('exit_walk_seconds' in seen)
    if record['status'] == 'complete':
        record.update(finish_lo=hit['arrival_lower']-start, finish_hi=hit['arrival_upper']-start,
                      finish_error_s=hit['forecast_error_seconds'])
    return record


def replay(args):
    from score_heldout_journeys import Router, branch_checker, observation_keys, read_visits
    router = Router(ROOT/'delhi_buses_static_gtfs_v1.zip', ROOT/'data', None, None)
    for day in DAYS:
        date = datetime.fromisoformat(day).date()
        stem = day + '-joint-'
        cases = json.loads((args.forecasts/(stem+'cases.json')).read_bytes())
        manifest = {r['id']: r for r in cases}
        if len(manifest) != 54:
            raise ValueError('Incomplete manifest')
        rows = []
        for arm in ARMS:
            ledger = args.forecasts/(stem+arm+'-forecasts.jsonl')
            batch = list(map(json.loads, ledger.read_bytes().splitlines()))
            if len(batch) != len(cases) or {r['id'] for r in batch} != manifest.keys():
                raise ValueError(f'Incomplete or duplicate requests in {ledger}')
            for r in batch:
                if any(r[k] != v for k, v in manifest[r['id']].items()):
                    raise ValueError('Request mismatch')
                rows.append((arm, r))
        index = (args.december if date.month == 12 else args.october)/(day+'.npz')
        stop = json.loads(index.with_suffix('.json').read_bytes())['to_receipt'] if date.month == 12 else 10**12
        wanted = {k for _, r in rows for j in r['journeys'][:1] for l in j['legs'] for k in observation_keys(l)}
        visits = read_visits(index, wanted)
        check = branch_checker(router, date)
        for arm, row in rows:
            yield score_one(row, arm, visits, stop, check)


def summarize(rows):
    arms = {a: {r['id']: r for r in rows if r['arm'] == a} for a in ARMS}
    for a, batch in arms.items():
        print(a, 'plans', sum(bool(r['plan']) for r in batch.values()), '/', len(batch))
        for k in ('pickup_error_s', 'finish_error_s'):
            errors = [abs(float(r[k]))/60 for r in batch.values() if r[k] != '']
            if errors:
                print(k, len(errors), 'mean %.2f median %.2f' % (mean(errors), median(errors)))
    for other in ('joint_base', 'raftaar'):
        print('Joint Atlas vs', other)
        for k in ('pickup_error_s', 'finish_error_s'):
            pairs = [(r, arms[other][i]) for i, r in arms['joint_final'].items()
                     if r[k] != '' and arms[other][i][k] != '']
            if not pairs:
                continue
            a, b = zip(*[(abs(float(x[k]))/60, abs(float(y[k]))/60) for x,y in pairs])
            print(k, len(a), 'mean %.2f vs %.2f, median %.2f vs %.2f' % (mean(a),mean(b),median(a),median(b)),
                  'closer',sum(x<y for x,y in zip(a,b)),sum(x>y for x,y in zip(a,b)))
            if k == 'finish_error_s':
                early = sum(float(x['finish_hi']) < float(y['finish_lo']) for x,y in pairs)
                late = sum(float(y['finish_hi']) < float(x['finish_lo']) for x,y in pairs)
                print('earlier / later / overlapping',early,late,len(a)-early-late)
                saved = [(float(y['finish_lo']) + float(y['finish_hi'])
                          - float(x['finish_lo']) - float(x['finish_hi'])) / 120 for x,y in pairs]
                print('Minutes saved at interval midpoints, mean %.2f median %.2f' %
                      (mean(saved), median(saved)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', type=Path, default=ROOT/'docs/joint-comparison.csv')
    for name in ('forecasts','october','december'):
        parser.add_argument('--'+name, type=Path)
    args = parser.parse_args()
    if args.forecasts:
        results = list(replay(args))
        with args.csv.open('x', encoding='utf8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=results[0], lineterminator='\n')
            writer.writeheader()
            writer.writerows(results)
    with args.csv.open(encoding='utf8', newline='') as f:
        results = list(csv.DictReader(f))
    groups = {a: {r['id']: (r['origin'], r['destination'], r['depart'], r['sample'])
                  for r in results if r['arm'] == a} for a in ARMS}
    if (len(results) != len(ARMS)*54*len(DAYS)
            or any(len(g) != 54*len(DAYS) or g != groups[ARMS[0]] for g in groups.values())):
        raise ValueError('Expected a complete paired panel with identical requests')
    print('Test requests only')
    summarize([r for r in results if r['sample'] == 'test'])
    print('After midnight')
    summarize([r for r in results if r['band'] == '00:30'])
    for day in DAYS:
        print(day)
        summarize([r for r in results if r['depart'].startswith(day)])
