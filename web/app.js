"use strict";

const $ = id => document.getElementById(id);
const demoDeparture = "2026-10-15T08:45";
const points = {origin: null, destination: null};
const ui = {data: null, selected: 0, submitted: null, request: 0, picking: null, bounds: null};
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const timeFormat = new Intl.DateTimeFormat("en-GB", {timeZone:"Asia/Kolkata", hour:"2-digit", minute:"2-digit"});
const exactFormat = new Intl.DateTimeFormat("en-GB",{timeZone:"Asia/Kolkata",hour:"2-digit",minute:"2-digit",second:"2-digit"});
const opens502Replay = new URLSearchParams(location.search).get("replay")==="502";
let originRevision = 0;
let map, routeLayer, labelLayer, roadLayer, comparisonRequest;
const svgNS = "http://www.w3.org/2000/svg";

function element(tag, className, content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined) node.textContent = content;
  return node;
}
function icon(name) {
  const svg = document.createElementNS(svgNS, "svg");
  svg.setAttribute("class","ico");
  svg.setAttribute("aria-hidden","true");
  const use = document.createElementNS(svgNS, "use");
  use.setAttribute("href","#ico-"+name);
  svg.append(use);
  return svg;
}
function button(text, className, click) {
  const node = element("button", className, text);
  node.type = "button";
  node.addEventListener("click",click);
  return node;
}
function duration(seconds) {
  const n = Number(seconds);
  if (!Number.isFinite(n)) return "—";
  if (n > 0 && n < 30) return "<1 min";
  const mins = Math.round(n / 60);
  return mins >= 60 ? Math.floor(mins/60)+" h"+(mins%60 ? " "+mins%60+" min" : "") : mins+" min";
}
function waitDuration(seconds) {
  return seconds > 0 && seconds < 60 ? segmentTime(seconds) : duration(seconds);
}
function timeText(value) {
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? "—" : timeFormat.format(date);
}
function exactTime(value) {
  return value && Number.isFinite(new Date(value).valueOf())?exactFormat.format(new Date(value)):"—";
}
function arrivalText(start,end,withSeconds=false) {
  const day=value=>Math.floor((Date.parse(value)+330*60000)/86400000);
  return (withSeconds?exactTime(end):timeText(end))+(day(end)>day(start)?" (+1 day)":"");
}
function timeRange(start,end) {
  if (timeText(start)!==timeText(end) || start===end) return timeText(start)+"–"+arrivalText(start,end);
  const seconds=new Intl.DateTimeFormat("en-GB",{timeZone:"Asia/Kolkata",hour:"2-digit",minute:"2-digit",second:"2-digit"});
  return seconds.format(new Date(start))+"–"+seconds.format(new Date(end));
}
function segmentTime(seconds) {
  if (!Number.isFinite(seconds)) return "—";
  const n=Math.round(seconds);
  if (n<60) return n+" s";
  return Math.floor(n/60)+" min"+(n%60?" "+n%60+" s":"");
}
function distanceText(metres) {
  return metres<1000?Math.round(metres)+" m":(metres/1000).toFixed(2)+" km";
}
function pedestrianAccessNote(walk) {
  const notes=[];
  if (walk.estimated) notes.push(walk.warning || "No mapped path. Check the walk and crossings before travelling.");
  if (walk.alternate_snap) notes.push("The nearest street did not connect. Check the short approach to the alternative street on the map.");
  if (walk.uses_steps) notes.push("This walk uses stairs.");
  if (walk.inferred_crossing_access_m>0) {
    notes.push("About "+distanceText(walk.inferred_crossing_access_m)+" of the approach to the crossing is estimated. Check the entrance on arrival.");
  }
  return notes.join(" ");
}
function localNow() {
  return new Date(Date.now()+330*60000).toISOString().slice(0,16);
}
function sourceName(text) {
  const archived=ui.submitted?.replay || ui.submitted?.depart?.startsWith("2026-10-15");
  const labels = {gps_historical:"Historical GPS", gps_historical_recent:"Historical GPS + recent passages",
    gps_live_segment:"Live GPS segment estimate", upstream_gps:"Approaching bus GPS",
    live_inferred:archived?"Inferred from an archived stop prediction":"Inferred from a live stop prediction", same_location:"Same location",
    timetable:"Timetable", schedule:"Timetable", live:archived?"Archived vehicle feed":"Live service update", same_stop:"Same stop",
    replay:"Archived GPS", gps_replay:"Archived GPS", ordered_stops:"Stop sequence",
    gtfs_shape:"Published route shape", gps:"GPS", gps_passage_history:"Past GPS sightings at this stop", osm:"OpenStreetMap footpaths"};
  return [...new Set(String(text || "").split(",").map(s => s.trim()).filter(Boolean)
    .map(s => labels[s] || s.replaceAll("_"," ")))].join(" · ");
}
function boardingBasis(source) {
  if (source==="gps_passage_history") return "Typical wait from previous GPS sightings";
  if (source==="upstream_gps") return "Estimated from this bus’s GPS";
  if (source==="live") return "Operator stop prediction";
  if (source==="live_inferred") return "Estimated from an operator update";
  if (source==="schedule" || source==="timetable") return "Timetable estimate";
  if (source==="gps_live_segment" || source==="gps_historical_recent") return "Estimated from recent bus travel times";
  if (source==="gps_historical" || source==="gps_replay" || source==="replay") return "Estimated from past bus travel times";
  return sourceName(source);
}
function busLines(leg, compact=false) {
  const names=[...new Set((leg.boarding_routes || []).map(item=>item.route).filter(Boolean))];
  if (compact && names.length>2) return names[0]+" +"+(names.length-1)+" more";
  return names.length?names.join(" or "):String(leg.route || leg.route_id || "Bus");
}
function connectionNote(journey) {
  const change=journey.connection_update;
  if (!change) return "";
  const at=t=>arrivalText(journey.departure,t);
  const why="To catch the "+change.missed_route+" at "+at(change.missed_departure)+" from "+change.missed_stop+
    ", you would need to board at "+change.delayed_stop+" by "+at(change.board_by)+
    ". Around that time of day, GPS usually saw a bus near "+at(change.typical_pickup)+". ";
  const coverage=change.sighted_checks*2<change.samples?"GPS coverage was limited. ":"";
  if (change.status==="backup") return why+"For someone reaching the stop at your estimated time, a bus appeared in time on "+
    change.on_time_days+" of "+change.eligible_days+" similar days. We kept the earlier option and found a backup.";
  return why+coverage+(change.status==="replanned"?
    "Atlas searched again from that later time. The directions below include the new waits and walks.":
    "Atlas found no later connection within your search limits. The arrival below depends on catching the earlier bus.");
}
function delayedPickup(journey) {
  if (journey.boardingAlert || journey.boarding_status==="only_if_bus_is_present" ||
      journey.connection_update?.status==="backup") return null;
  const bus=journey.legs.find(l=>l.mode==="bus"), f=bus?.first_bus_forecast;
  if (!f || (!f.connection_at_risk && Date.parse(f.at)-Date.parse(bus.departure)<300000)) return null;
  const clock=t=>arrivalText(journey.departure,t);
  return {
    time:clock(f.at),
    scenario:"If you board at "+clock(bus.departure)+", you could arrive at "+clock(journey.arrival)+" ("+duration(journey.duration_seconds)+").",
    reason:(f.sighted_checks*2<f.samples?"GPS coverage was limited. ":"")+
      "Past GPS suggests a first bus around "+clock(f.at)+". "+
      (f.connection_at_risk?"You could miss the change.":"A later bus would change the arrival time.")
  };
}
function boardingTimeText(leg, formattedTime, compact=false) {
  if (!leg.boarding_estimate && leg.boarding_routes?.length>1) {
    return leg.route+" expected at "+formattedTime+" · other lines can get you there";
  }
  return "Board "+busLines(leg,compact)+(leg.boarding_estimate?" around ":" at ")+formattedTime;
}
function boardingObservation(position) {
  return position ? "Bus GPS recorded upstream at "+exactTime(position.observed_at)+
    ", received at "+exactTime(position.received_at)+" IST." : "";
}
function departureStatus(departure) {
  if (!departure) return "";
  switch (departure.status) {
    case "confirmed_departure": return "GPS confirmed the bus left its first stop";
    case "seen_in_service": return "GPS saw this bus in service";
    case "at_origin": return "GPS saw this bus at its first stop";
    case "unconfirmed": return "Departure from first stop unconfirmed by GPS";
    default: return "";
  }
}
function departureDetails(departure) {
  const status=departureStatus(departure);
  if (!status) return null;
  const info=element("details","service-list departure-evidence");
  info.append(element("summary",null,status));
  info.append(element("p","leg-source","Scheduled to start at "+timeText(departure.scheduled_at)+
    " from "+departure.origin.name+"."));
  const stop=departure.observed_stop?.name, stamp=departure.observed_at;
  if (departure.status==="confirmed_departure") {
    info.append(element("p","leg-source","GPS saw this bus at its first stop at "+exactTime(departure.origin_observed_at)+
      ", then at "+stop+" at "+exactTime(stamp)+"."));
  } else if (stop && stamp) {
    const note=departure.status==="at_origin"?" A later report is needed to confirm it left.":
      " Its departure time from the first stop is unknown.";
    info.append(element("p","leg-source","GPS placed this bus at "+stop+" at "+exactTime(stamp)+"."+note));
  } else {
    const date=new Intl.DateTimeFormat("en-GB",{timeZone:"Asia/Kolkata",day:"numeric",month:"short"}).format(new Date(departure.as_of));
    info.append(element("p","leg-source","As of "+timeText(departure.as_of)+" IST on "+date+
      ", Atlas had no GPS report confirming this scheduled bus had left its first stop."));
  }
  return info;
}
async function getJSON(path, params={}, signal) {
  const url = new URL(path, location.origin);
  Object.entries(params).forEach(([k,v]) => url.searchParams.set(k,v));
  const response = await fetch(url,{signal,headers:{Accept:"application/json"}});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const explanation=[data.detail,data.error,data.message].find(value=>typeof value==="string");
    throw Error(explanation || "Request failed ("+response.status+").");
  }
  return data;
}
function showMessage(text, isError=false) {
  $("message").textContent=text;
  $("message").classList.toggle("error", isError);
}
function markReplay() {
  $("replay-active").hidden = $("depart").value !== demoDeparture;
}
function viewDetails() {
  const panel=$("details");
  panel.focus({preventScroll:true});
  panel.scrollIntoView({block:"start",behavior:reducedMotion?"instant":"smooth"});
}
function viewOptions() {
  $("options").focus({preventScroll:true});
  $("options").scrollIntoView({block:"start",behavior:reducedMotion?"instant":"smooth"});
}
function resultContext(departure) {
  const node=$("result-context");
  node.hidden=!departure;
  if (!departure) return;
  const prefix=ui.submitted?.replay?"Archived live feed":departure.startsWith(demoDeparture) ? "Historical departure" :
    departure.slice(0,10)<localNow().slice(0,10) ? "Historical departure" : "Departure";
  const day=new Intl.DateTimeFormat("en-GB",{timeZone:"Asia/Kolkata",day:"numeric",month:"short",year:"numeric"})
    .format(new Date(departure));
  node.textContent=prefix+" · "+day+" at "+(ui.submitted?.replay?exactTime(departure):timeText(departure))+" IST";
  if (departure==="2026-11-22T15:00:00+05:30" && ui.submitted?.from==="28.568914,77.213693" &&
      ui.submitted.to==="28.56661,77.246373") {
    const link=element("a",null,"What GPS recorded at AIIMS");
    link.href="/field-trials.html#aiims-departures";
    node.append(" · ",link);
  }
}
function setPoint(which, item) {
  if (which === "origin") resetLocationRequest();
  points[which] = item;
  $(which).value = item.name;
  $(which).removeAttribute("aria-invalid");
}
function resetLocationRequest() {
  originRevision++;
  $("use-location").disabled = false;
  $("location-status").textContent = "";
}

function useCurrentLocation() {
  cancelPick();
  resetLocationRequest();
  const revision = originRevision;
  const button = $("use-location"), status = $("location-status");
  const fallback = "Enter a Delhi stop or use the map pin beside From.";
  if (!window.isSecureContext || !navigator.geolocation) {
    status.textContent = "Location is unavailable in this browser. " + fallback;
    return;
  }
  button.disabled = true;
  status.textContent = "Finding your location…";
  function locate(retry) {
    const options = retry
      ? {enableHighAccuracy:true, timeout:20000, maximumAge:0}
      : {enableHighAccuracy:false, timeout:15000, maximumAge:60000};

    function failed(error) {
      if (revision !== originRevision) return;
      if (!retry && (error?.code === 2 || error?.code === 3)) {
        status.textContent = "Still looking for your location. You can also use the map pin beside From.";
        locate(true);
        return;
      }
      button.disabled = false;
      const reason = error?.code === 1 ? "Location permission was denied. You can allow it in your browser settings."
        : error?.code === 3 ? "Your device did not return a location in time. Check that device location is on and try again."
        : "Your device could not provide a recent location. Check that device location is on and try again.";
      status.textContent = reason + " " + fallback;
    }

    function found(position) {
      if (revision !== originRevision) return;
      const {latitude, longitude, accuracy} = position.coords;
      const ageMs = Date.now() - position.timestamp;
      if (!Number.isFinite(latitude) || !Number.isFinite(longitude) ||
          !Number.isFinite(position.timestamp) || ageMs < 0 || ageMs > 60000) {
        failed({code:2});
        return;
      }
      button.disabled = false;
      // Bounds of the Delhi pedestrian map in data/walk-meta.json (south, west, north, east).
      if (latitude < 28.25 || latitude > 28.96 || longitude < 76.78 || longitude > 77.55) {
        status.textContent = "Your location is outside the Delhi map. " + fallback;
        return;
      }
      setPoint("origin",{lat:Number(latitude.toFixed(5)),lon:Number(longitude.toFixed(5)),name:"Current location"});
      const hasAccuracy = Number.isFinite(accuracy) && accuracy > 0;
      const precision = hasAccuracy ? " (within about " + Math.ceil(accuracy) + " m)" : "";
      const ageSeconds = Math.floor(ageMs / 1000);
      const age = ageSeconds >= 5 ? " The reading is " + ageSeconds + " seconds old." : "";
      const guidance = !hasAccuracy || accuracy > 100
        ? " This estimate could be on a different street. Use the map pin beside From to choose your exact starting point."
        : " Choose Find journeys to use it.";
      status.textContent = "Starting point set" + precision + "." + age + guidance;
    }

    try {navigator.geolocation.getCurrentPosition(found, failed, options);}
    catch {failed();}
  }
  locate(false);
}

function endpointValue(id) {
  return points[id] && $(id).value === points[id].name
    ? String(points[id].entrance_id ?? points[id].id ?? (points[id].lat+","+points[id].lon)) : $(id).value.trim();
}

function platformDetail(stop, matches) {
  if (stop.entrance_id) return "Metro entrance · " + stop.street;
  const detail = "Stop " + stop.id;
  if (stop.via_stop) return detail + " · Some buses continue to " + stop.via_stop;
  const peers = matches.filter(item => item.name.trim().toLowerCase() === stop.name.trim().toLowerCase());
  if (peers.length < 2) return detail;
  if (peers.length === 2) {
    const other = peers.find(item => item.id !== stop.id);
    if (other) {
      const north = (stop.lat - other.lat) * 111320;
      const east = (stop.lon - other.lon) * 111320 * Math.cos(stop.lat * Math.PI / 180);
      const metres = Math.hypot(north, east);
      if (metres >= 5) {
        const directions = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"];
        const bearing = Math.round(Math.atan2(east, north) / (Math.PI / 4));
        return detail + " · " + distanceText(metres) + " " + directions[(bearing + 8) % 8] + " of the other stop";
      }
    }
  }
  return detail + " · " + stop.lat.toFixed(5) + ", " + stop.lon.toFixed(5);
}

function enableStopSearch(id) {
  const input = $(id), list = $(id + "-list"), picker = $(id + "-picker");
  const status = $(id + "-search-status");
  let items = [], chosen = -1, timer, request;
  let selectOnClick = false, justSelected = false;

  function close() {
    clearTimeout(timer);
    request?.abort();
    request = null;
    items = [];
    chosen = -1;
    picker.hidden = true;
    list.hidden = true;
    list.replaceChildren();
    status.textContent = "";
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }

  function tell(text) {
    picker.hidden = false;
    status.textContent = text;
  }

  function select(i) {
    setPoint(id, items[i]);
    close();
    justSelected = true;
  }

  function highlight(i) {
    chosen = i;
    Array.from(list.children).forEach((node, j) => node.setAttribute("aria-selected", String(i === j)));
    const option = list.children[i];
    input.setAttribute("aria-activedescendant", option.id);
    option.scrollIntoView({block:"nearest"});
  }

  function refresh(initialArrow) {
    close();
    const query = input.value.trim();
    if (!query || /^[-+]?(?:\d+(?:\.\d*)?|\.\d+)\s*,/.test(query)) return;
    if (points[id] && !points[id].id && input.value === points[id].name) return;
    if (query.length < 2) {
      tell("Type at least two characters to find a stop.");
      return;
    }
    timer = setTimeout(async () => {
      const controller = new AbortController();
      request = controller;
      tell("Looking up stops…");
      try {
        const data = await getJSON("/stops", {q:query,include_entrances:true}, controller.signal);
        if (controller.signal.aborted || input.value.trim() !== query || document.activeElement !== input) return;
        items = data.stops || [];
        if (!items.length) {
          tell("No matching stops. Try a shorter name or use the map pin.");
          return;
        }
        tell(items.some(item => item.entrance_id) ? "Choose a stop or station entrance" :
          items.length === 1 ? "Choose this stop" : "Choose a stop");
        items.forEach((item, i) => {
          const li = element("li");
          li.id = id + "-suggestion-" + i;
          li.setAttribute("role", "option");
          li.setAttribute("aria-selected", "false");
          li.append(element("strong", null, item.name), element("small", null, platformDetail(item, items)));
          li.addEventListener("pointerdown", e => e.preventDefault());
          li.addEventListener("click", () => select(i));
          list.append(li);
        });
        list.hidden = false;
        input.setAttribute("aria-expanded", "true");
        if (initialArrow) highlight(initialArrow === "ArrowDown" ? 0 : items.length - 1);
      } catch {
        if (!controller.signal.aborted) tell("Couldn’t load stops. Try again or use the map pin.");
      }
    }, 180);
  }

  input.addEventListener("pointerdown", () => {
    selectOnClick = document.activeElement !== input || justSelected;
    justSelected = false;
  });
  input.addEventListener("focus", () => {
    if (ui.picking) cancelPick();
    input.select();
    refresh();
  });
  input.addEventListener("click", () => {
    // Some browsers place the caret after the focus event on the first tap.
    if (selectOnClick) input.select();
    selectOnClick = false;
  });
  input.addEventListener("input", () => {
    if (id === "origin") resetLocationRequest();
    points[id] = null;
    justSelected = false;
    input.removeAttribute("aria-invalid");
    refresh();
  });
  $(id + "-clear").addEventListener("click", () => {
    input.value = "";
    input.focus();
    input.dispatchEvent(new Event("input", {bubbles:true}));
  });
  input.addEventListener("blur", close);
  input.form.addEventListener("submit", close);
  input.addEventListener("keydown", event => {
    if (event.isComposing) return;
    if (event.key === "Escape") { close(); return; }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!items.length) { refresh(event.key); return; }
      const step = event.key === "ArrowDown" ? 1 : -1;
      const next = chosen < 0 ? (step === 1 ? 0 : items.length - 1) : (chosen + step + items.length) % items.length;
      highlight(next);
    } else if (event.key === "Enter" && chosen >= 0) {
      event.preventDefault();
      select(chosen);
    }
  });
}

// Context labels are geographic landmarks; trip endpoints and stops come from the API.
const places = [
  ["New Delhi",28.625,77.199,"city",10],["OLD DELHI",28.657,77.220,"",11],
  ["CIVIL LINES",28.680,77.217,"",12],["KAROL BAGH",28.650,77.188,"",12],
  ["DARYAGANJ",28.645,77.248,"",12],["CONNAUGHT PLACE",28.632,77.219,"",12],
  ["CHANAKYAPURI",28.596,77.177,"",12],["LODHI COLONY",28.583,77.222,"",12],
  ["LAJPAT NAGAR",28.570,77.242,"",12],["NEHRU PLACE",28.548,77.253,"",12],
  ["HAUZ KHAS",28.551,77.205,"",12],["MAYUR VIHAR",28.606,77.293,"",12],
  ["Red Fort",28.657,77.240,"landmark",13],["India Gate",28.613,77.229,"landmark",12],
  ["Lodhi Garden",28.593,77.219,"landmark",13],["Humayun’s Tomb",28.593,77.250,"landmark",13],
  ["Lotus Temple",28.553,77.258,"landmark",13],["Yamuna",28.627,77.268,"water",11]
];
function updateLabels() {
  labelLayer.clearLayers();
  const zoom=map.getZoom();
  places.forEach(([name,lat,lon,kind,minZoom]) => {
    if (zoom<minZoom) return;
    const label=element("div","place-label "+kind,name);
    L.marker([lat,lon],{pane:"atlasLabels",interactive:false,keyboard:false,
      icon:L.divIcon({html:label,className:"",iconSize:[110,18],iconAnchor:[55,9]})}).addTo(labelLayer);
  });
}
function lockMapToRoute() {
  if (!map) return;
  if (ui.bounds && ui.bounds.isValid()) {
    map.fitBounds(ui.bounds,{padding:[45,44],maxZoom:15,animate:!reducedMotion});
  } else map.setView([28.618,77.224],12);
}
function cancelPick() {
  ui.picking=null;
  $("map-prompt").hidden=true;
  $("map").classList.remove("is-picking");
  ["origin","destination"].forEach(id => $(id+"-map").setAttribute("aria-pressed","false"));
}
function pickPoint(latlng) {
  if (!ui.picking) return;
  const target=ui.picking, lat=Number(latlng.lat.toFixed(5)), lon=Number(latlng.lng.toFixed(5));
  setPoint(target,{id:null,lat,lon,name:lat.toFixed(5)+", "+lon.toFixed(5)});
  cancelPick();
  if (routeLayer) {
    L.circleMarker([lat,lon],{radius:6,color:"#fff",fillColor:"#4246a5",fillOpacity:1,weight:2})
      .addTo(routeLayer).bindTooltip(target==="origin" ? "Selected origin" : "Selected destination").openTooltip();
  }
  $(target+"-map").focus({preventScroll:true});
}
function startPick(target) {
  if (target === "origin") resetLocationRequest();
  if (!map) {
    showMessage("Map selection is unavailable. Enter a stop or latitude, longitude instead.",true);
    return;
  }
  if (ui.picking===target) {cancelPick();return;}
  cancelPick();
  ui.picking=target;
  $(target+"-map").setAttribute("aria-pressed","true");
  $("map-prompt").firstElementChild.textContent="Choose your "+(target==="origin"?"starting point":"destination")+
    ". Tap the map, or pan with arrow keys and press Enter.";
  $("map-prompt").hidden=false;
  $("map").classList.add("is-picking");
  $("map").focus({preventScroll:true});
  if (window.innerWidth<=700) $("map-section").scrollIntoView({block:"center",behavior:reducedMotion?"instant":"smooth"});
}
async function initializeMap() {
  if (!window.L) {
    $("map-unavailable").textContent="Map unavailable. Journey search and directions are available below.";
    $("map-unavailable").hidden=false;
    $("fit-map").disabled=true;
    return;
  }
  map=L.map("map",{zoomControl:false,preferCanvas:true,minZoom:9,maxZoom:18,zoomAnimation:!reducedMotion});
  map.setView([28.618,77.224],12);
  map.createPane("atlasRoads").style.zIndex=330;
  map.createPane("atlasLabels").style.zIndex=360;
  map.createPane("atlasRoutes").style.zIndex=400;
  map.getPane("atlasLabels").style.pointerEvents="none";
  labelLayer=L.layerGroup().addTo(map);
  routeLayer=L.layerGroup().addTo(map);
  roadLayer=L.layerGroup().addTo(map);
  L.control.zoom({position:"topright"}).addTo(map);
  map.attributionControl.setPrefix(false);
  map.attributionControl.addAttribution('© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors</a>');
  map.on("zoomend",updateLabels);
  map.on("click",event => pickPoint(event.latlng));
  $("map").addEventListener("keydown",event => {
    if (ui.picking && event.key==="Enter") {event.preventDefault();pickPoint(map.getCenter());}
    if (event.key==="Escape") cancelPick();
  });
  updateLabels();
  if (window.ResizeObserver) new ResizeObserver(() => map.invalidateSize()).observe($("map"));
  try {
    const geo=await getJSON("/map/context");
    if (!geo.features?.length) throw Error("Empty basemap");
    const styles = {river:{weight:5,color:"#9fc8d4",fillColor:"#aed0da",fillOpacity:.85},
      arterial:{weight:2.5,color:"#b4c2bd"},street:{weight:.9,color:"#c6d1cc"}};
    const rank = {river:0,street:1,arterial:2};
    const ordered={...geo,features:[...geo.features].sort((a,b) =>
      (rank[a.properties?.kind]??1) - (rank[b.properties?.kind]??1))};
    L.geoJSON(ordered,{pane:"atlasRoads",interactive:false,
      style:f => ({pane:"atlasRoads",lineCap:"round",opacity:1,...(styles[f.properties?.kind] || styles.street)})}).addTo(roadLayer);
    L.geoJSON(ordered,{pane:"atlasRoads",interactive:false,filter:f=>f.properties?.kind==="arterial",
      style:{pane:"atlasRoads",color:"#fcfcf7",weight:1.1,opacity:.92}}).addTo(roadLayer);
  } catch {
    $("map-section").querySelector(".map-label span").textContent="Street background unavailable";
  }
}
function endpointMarker(point, which) {
  if (!point || !Number.isFinite(Number(point.lat)) || !Number.isFinite(Number(point.lon))) return;
  const position=[Number(point.lat),Number(point.lon)];
  const marker=element("div","pin-marker "+which);
  marker.append(element("span",null,which==="both" ? "A/B" : which==="origin" ? "A" : "B"));
  const title=(which==="both"?"Origin and destination: ":which==="origin"?"From ":"To ")+point.name;
  const label=element("span",null,point.name);
  L.marker(position,{title,alt:title,icon:L.divIcon({html:marker,className:"",iconSize:[29,29],iconAnchor:[5,26]})})
    .addTo(routeLayer).bindTooltip(label,{className:"endpoint-label",permanent:true,direction:which==="destination"?"left":"right",offset:which==="destination"?[-2,-12]:[15,-14]});
}
function sameLocation(journey) {
  if (!journey || journey.duration_seconds!==0) return false;
  if (journey.legs?.some(leg=>leg.source==="same_location")) return true;
  const a=ui.data?.origin,b=ui.data?.destination;
  return Boolean(a && b && a.lat===b.lat && a.lon===b.lon && !(journey.legs || []).some(leg=>leg.mode==="bus"));
}
function routeLegend(journey) {
  const box=$("map-keys");
  box.replaceChildren();
  const buses=(journey?.legs || []).filter(leg=>leg.mode==="bus");
  function key(label,style) {
    const item=element("span");
    item.append(element("i",style),label);
    box.append(item);
  }
  if (buses.length) buses.forEach((leg,i)=>key(busLines(leg,true),i%2?"key-bus second":"key-bus"));
  else if (!journey) key("Bus","key-bus");
  if (!journey || journey.legs?.some(leg=>leg.mode==="walk" && leg.seconds>0)) key("Walk","key-walk");
  if (buses.some(leg=>leg.geometry_source==="ordered_stops")) key("Approximate path","key-approx");
}
function selectedSummary(journey) {
  const panel=$("route-summary");
  panel.replaceChildren();
  panel.hidden=!journey || sameLocation(journey);
  if (panel.hidden) return;
  const buses=journey.legs.filter(leg=>leg.mode==="bus");
  const onFoot=journey.kind==="walk_only";
  const conditional=journey.boarding_status==="only_if_bus_is_present";
  const clock=journey.boardingAlert?exactTime:timeText;
  const head=element("div","summary-head");
  head.append(element("span","summary-kicker",conditional?"If the bus is still boarding":journey.boardingAlert?"Later bus":onFoot?"Walking route":"Selected journey"),
    element("span","summary-direct",onFoot?distanceText(journey.legs[0].distance_m):
      journey.transfers?journey.transfers+" transfer"+(journey.transfers>1?"s":""):"Direct"));
  const caution=journey.legs.some(l=>l.possible_barrier)?"Check crossing":
    journey.legs.some(l=>l.estimated)?"Walk estimated":
    journey.connection_update?.status==="no_replacement"?"Change at risk":
    journey.connection_update?.status==="replanned"?"Revised journey":null;
  if (caution) head.firstChild.textContent=caution;
  const destination=journey.boardingAlert && !journey.egress_walk_seconds?buses.at(-1)?.to?.name:ui.data.destination?.name || "Destination";
  const arrival=element("div","summary-arrival");
  arrival.append(element("strong",null,clock(journey.arrival)),element("span",null,
    (conditional?"arrival if boarded":arrivalText(journey.departure,journey.arrival)===timeText(journey.arrival)?"arrival":"next-day arrival")+" · "+duration(journey.duration_seconds)+" total"));
  const stages=element("div","stage-track");
  stages.setAttribute("aria-hidden","true");
  let nBus=0;
  for (const leg of journey.legs) {
    if (leg.seconds<=0) continue;
    const segment=element("span","stage "+leg.mode+(leg.mode==="bus" && nBus++%2?" second":""));
    segment.style.flexGrow=String(leg.seconds);
    stages.append(segment);
  }
  const board=buses[0];
  const delay=delayedPickup(journey);
  if (delay) {
    arrival.replaceChildren(element("strong",null,delay.time),element("span",null,"typical first pickup"));
  }
  const boardLine=element("div","summary-board");
  if (board) {
    boardLine.append(icon("bus"),element("span",null,conditional?
      board.route+" departure forecast "+exactTime(journey.boardingAlert.predicted_departure):
      delay?delay.scenario:
      journey.connection_update?.status==="backup"?"Later connection available in directions":
      board.first_bus_forecast?"Typical first bus "+arrivalText(journey.departure,board.first_bus_forecast.at)+(board.first_bus_forecast.connection_at_risk?" · change at risk":" · past GPS"):
      board.pickup_outlook?.connection_at_risk?"The first wait could make you miss the change":
      board.pickup_outlook && !board.pickup_outlook.median_at?"First pickup uncertain. Check the wait below.":
      boardingTimeText(board,clock(board.departure),true)));
  } else if (onFoot) {
    boardLine.append(icon("walk"),element("span",null,"Assumed pace "+journey.legs[0].assumed_pace_m_s+" m/s"));
  }
  const directions=button("View directions","summary-action",viewDetails);
  directions.append(icon("next"));
  panel.append(head,arrival,element("div","summary-place",destination),stages,boardLine);
  const earlier=board?.same_platform_services?.find(s=>Date.parse(s.departure_at)<Date.parse(board.departure));
  if (earlier && !conditional) {
    panel.append(element("div","choice-boarding",earlier.route+" is due at the same platform at "+
      timeText(earlier.departure_at)+" and reaches "+board.to.name+" at "+timeText(earlier.alight_at)+"."));
  }
  const vehicleUpdates=new Set(["live","upstream_gps"]);
  const nextWithUpdate=board?.same_platform_services?.find(s=>vehicleUpdates.has(s.departure_source));
  if (!conditional && nextWithUpdate && nextWithUpdate!==earlier && !vehicleUpdates.has(board.calls?.[0]?.source)) {
    panel.append(element("div","choice-boarding",nextWithUpdate.route+" also serves these stops. "+
      boardingBasis(nextWithUpdate.departure_source)+" · due "+timeText(nextWithUpdate.departure_at)+"."));
  }
  panel.append(directions);
}
function showRoute(journey, nearbyStop=null) {
  routeLegend(journey);
  selectedSummary(nearbyStop ? null : journey);
  if (!map) return;
  routeLayer.clearLayers();
  const bounds=L.latLngBounds([]);
  let bus=0,transferCount=0;
  (journey?.legs || []).forEach(leg => {
    const coords=(leg.geometry || []).filter(c => Array.isArray(c) && c.length>=2 && c.every(Number.isFinite));
    if (coords.length<2 || leg.mode==="wait") return;
    const walking=leg.mode==="walk";
    const color=walking ? "#315f7b" : (bus++%2 ? "#454aa6" : "#d85621");
    const approximate=!walking && leg.geometry_source==="ordered_stops";
    L.polyline(coords,{pane:"atlasRoutes",weight:walking?7:8,color:"#fff",opacity:.94,interactive:false}).addTo(routeLayer);
    const line=L.polyline(coords,{pane:"atlasRoutes",color,weight:walking?4:5.5,dashArray:walking?"2 7":approximate?"9 6":undefined,
      opacity:1,lineCap:"round",lineJoin:"round"}).addTo(routeLayer);
    line.bindTooltip(element("span",null,walking?"Walk to "+leg.to.name:"Bus "+leg.route+" to "+leg.to.name+(leg.boarding_routes?.length>1?" · Example bus path":"")+(approximate?" · Approximate path":"")));
    bounds.extend(line.getBounds());
    if (!walking) {
      for (const stop of [leg.from,leg.to]) {
        if (stop?.lat==null) continue;
        L.circleMarker([stop.lat,stop.lon],{pane:"atlasRoutes",radius:4,color,weight:2,fillColor:"#fff",fillOpacity:1})
          .addTo(routeLayer).bindTooltip(element("span",null,stop.name));
      }
      if (++transferCount>1 && leg.from?.lat!=null) {
        const label=element("span",null,"Change to "+busLines(leg,true));
        L.circleMarker([leg.from.lat,leg.from.lon],{pane:"atlasRoutes",radius:6.5,weight:3,color:"#fff",fillColor:color,fillOpacity:1})
          .addTo(routeLayer).bindTooltip(label,{className:"transfer-label",permanent:true,direction:"right",offset:[9,5]});
      }
    }
  });
  if (nearbyStop) {
    L.circleMarker([nearbyStop.lat,nearbyStop.lon],{pane:"atlasRoutes",radius:7,weight:2,color:"#263650",fillColor:"#fff",fillOpacity:1})
      .addTo(routeLayer).bindTooltip(element("span",null,"Get off at "+nearbyStop.name),{permanent:true,direction:"top"});
    bounds.extend([nearbyStop.lat,nearbyStop.lon]);
  }
  const shared=sameLocation(journey);
  for (const id of shared?["origin"]:["origin","destination"]) {
    const point=ui.data?.[id];
    if (point?.lat!=null && point?.lon!=null) {
      endpointMarker(point,shared?"both":id);
      bounds.extend([point.lat,point.lon]);
    }
  }
  ui.bounds=bounds;
  lockMapToRoute();
}
function routeChip(leg,i) {
  const chip=element("span","route-chip"+(i%2?" alt":""));
  chip.append(icon("bus"),busLines(leg,true));
  return chip;
}
function sameBoardingJourney(journey, other) {
  if (!journey?.legs?.length || journey.legs.length!==other?.legs?.length || journey.arrival!==other.arrival) return false;
  return journey.legs.every((leg,i)=>{
    const otherLeg=other.legs[i];
    return leg.mode===otherLeg.mode && leg.departure===otherLeg.departure && leg.arrival===otherLeg.arrival &&
      leg.from?.id===otherLeg.from?.id && leg.to?.id===otherLeg.to?.id && leg.trip_id===otherLeg.trip_id &&
      leg.live_run_id===otherLeg.live_run_id;
  });
}
function choices() {
  const box=$("alternatives");
  box.replaceChildren();
  const options=ui.data?.journeys || [];
  const policy=ui.data?.balanced_choices;
  const primary=policy?.primary_count ?? Math.min(3,options.length);
  const more=element("details","more-journeys");
  const summary=element("summary",null,"More options");
  more.append(summary);
  const atDestination=options.length===1 && sameLocation(options[0]);
  const hasWalk=!!ui.data?.walking_alternative;
  const hasNearby=!!ui.data?.direct_from_nearby_platforms?.length;
  const hasEarly=!!ui.data?.earlier_boarding_options?.length;
  const hasPartial=!!ui.data?.nearby_alighting_option && !options.length;
  const hasOtherStarts=!!ui.data?.other_starting_stops?.length;
  $("mobile-results").hidden=!options.length && !hasWalk && !ui.boarding && !hasNearby && !hasEarly && !hasPartial && !hasOtherStarts;
  $("mobile-results").textContent=hasPartial && !hasWalk && !ui.boarding?"View bus to nearby stop ↓":
    (hasNearby || hasEarly) && !options.length && !hasWalk?"View departures ↓":
    ui.boarding?"View bus options ↓":hasWalk?(options.length?"View options ↓":"View walk ↓"):
    atDestination?"View result ↓":!options.length && hasOtherStarts?"View nearby stops ↓":"View "+options.length+" journey"+(options.length!==1?"s":"")+" ↓";
  $("option-count").hidden=!options.length || atDestination || !!ui.boarding;
  $("option-count").textContent=String(options.length);
  if (atDestination) {
    const card=element("div","at-destination");
    card.append(icon("pin"),element("span",null,(ui.data.destination?.name || "Selected location")+" · 0 min"));
    box.append(card);
    return;
  }
  const partial=ui.data?.nearby_alighting_option;
  if (partial?.final_walk_budget_seconds) {
    const stop=partial.alighting_stop.name;
    box.append(button("Compare a direct bus to "+stop+" if you know the last walk","text-btn",()=>{
      const heading=$("nearby-alighting-title");
      heading.focus({preventScroll:true});
      heading.scrollIntoView({block:"center",behavior:reducedMotion?"instant":"smooth"});
    }));
  }
  options.forEach((journey,index) => {
    if (sameBoardingJourney(journey,ui.boarding?.fallback_itinerary)) return;
    const selected=index===ui.selected;
    const choice=button("","journey-choice",() => selectJourney(index));
    choice.dataset.index=String(index);
    choice.setAttribute("aria-pressed",String(selected));
    choice.setAttribute("aria-label","Journey "+(index+1)+", arrival "+arrivalText(journey.departure,journey.arrival)+", "+duration(journey.duration_seconds));
    const top=element("div","choice-top");
    const arrival=element("span","choice-time");
    arrival.append(element("small",null,"Arrive")," "+arrivalText(journey.departure,journey.arrival));
    top.append(arrival,element("span","choice-duration",duration(journey.duration_seconds)));
    const bottom=element("div","choice-bottom"), chain=element("span","route-chain");
    const buses=(journey.legs || []).filter(l=>l.mode==="bus");
    if (buses.length) choice.setAttribute("aria-label","Journey "+(index+1)+", arrival "+arrivalText(journey.departure,journey.arrival)+
      ", "+duration(journey.duration_seconds)+", "+boardingTimeText(buses[0],timeText(buses[0].departure))+
      ", total wait "+waitDuration(journey.wait_seconds)+", "+duration(journey.walk_seconds)+" on foot");
    buses.forEach((leg,i) => chain.append(routeChip(leg,i)));
    if (!chain.children.length) chain.append(icon("walk"),"Walk");
    let serviceType=journey.transfers>0?journey.transfers+" transfer"+(journey.transfers===1?"":"s"):"Direct";
    if (!journey.transfers && options[0].transfers>0) {
      const difference=journey.duration_seconds-options[0].duration_seconds;
      serviceType=difference===0?"Direct · same arrival":"Direct · "+duration(Math.abs(difference))+(difference>0?" later":" sooner");
    }
    bottom.append(chain,element("span","subtle",serviceType));
    choice.append(top,bottom);
    if (journey.connection_update) {
      const note=journey.connection_update.status==="backup"?"Later connection available in directions.":
        journey.connection_update.status==="replanned"?
        "Updated for a likely missed change. See the earlier option in directions.":
        "Only if you make the early connection. No later option found on this route.";
      choice.append(element("div","unmapped-walk",note));
      choice.setAttribute("aria-label",choice.getAttribute("aria-label")+". "+note);
    }
    if (journey.legs.some(leg=>leg.estimated)) {
      const walks=journey.legs.filter(l=>l.estimated);
      const warning="Unmapped walk · about "+duration(walks.reduce((sum,l)=>sum+l.seconds,0))+
        (walks.some(l=>l.possible_barrier)?". Possible barrier. Check access.":". Check the path.");
      choice.append(element("div","unmapped-walk",warning));
      choice.setAttribute("aria-label",(choice.getAttribute("aria-label") || "")+". "+warning);
    }
    if (journey.boarding_options?.length) {
      const count=[journey,...journey.boarding_options].reduce((n,trip)=>
        n+trip.legs.filter(l=>l.mode==="bus").at(-1).boarding_routes.length,0);
      choice.append(element("div","choice-boarding",count+" possible lines "+
        (journey.transfers?"after the final change":"from this stop")+". Open directions to see where to get off each bus."));
    }
    const record=buses[0]?.pickup_history, outlook=buses[0]?.pickup_outlook;
    const forecast=buses[0]?.first_bus_forecast;
    if (record && !outlook && !forecast && 2*record.days<record.eligible_days) {
      choice.append(element("div","choice-boarding","The first wait is uncertain. In the half hour after you’d reach this stop, GPS recorded a listed bus on "+
        record.days+" of "+record.eligible_days+" similar days. The records can miss buses."));
    }
    const delay=delayedPickup(journey);
    let pickupNote="";
    if (outlook || forecast) {
      let note;
      if (forecast) {
        const typical=arrivalText(journey.departure,forecast.at);
        const sparse=forecast.sighted_checks*2<forecast.samples;
        note=sparse?"Few GPS reports. When a bus appeared, the typical pickup was "+typical+".":
          "Typical first bus around "+typical+" on similar days.";
        if (forecast.connection_at_risk) note+=" You could miss the change.";
        if (delay) {
          arrival.replaceChildren(element("small",null,"Typical pickup")," "+delay.time);
          top.replaceChildren(arrival,element("span","choice-duration",duration(journey.walk_seconds)+" walk"));
          note=delay.reason;
          choice.setAttribute("aria-label","Journey "+(index+1)+", "+buses.map(b=>b.route).join(" then ")+". "+delay.scenario);
        }
      } else if (outlook.median_at) {
        const typical=arrivalText(journey.departure,outlook.median_at);
        const planned=arrivalText(journey.departure,buses[0].departure);
        note=typical===planned?"Past GPS reports also suggest a pickup around "+typical+".":
          "On similar days, GPS typically saw the first of these buses around "+typical+".";
        if (outlook.connection_at_risk) note+=" You could miss the change shown.";
      } else {
        note="The wait is uncertain. Fewer than half the checks found a bus within three hours.";
        if (outlook.observed_wait_s!=null) note+=" When GPS did see one, the typical wait was "+waitDuration(outlook.observed_wait_s)+".";
      }
      pickupNote=note;
      choice.setAttribute("aria-label",choice.getAttribute("aria-label")+". "+note);
    }
    const risks=journey.transfer_risk || [];
    if (risks.length) {
      const known=risks.filter(r=>r.probability!=null).sort((a,b)=>a.probability-b.probability);
      const r=known[0];
      const text=r
        ? "We estimate there was time to change to "+r.route+" on "+r.on_time_days+" of "+r.checked_days+" past days with enough data."+(known.length<risks.length?" Other changes have limited data.":"")
        : "Too little GPS history to judge the change.";
      choice.append(element("div","choice-boarding transfer-chance",text));
      choice.setAttribute("aria-label",choice.getAttribute("aria-label")+". "+text);
    }
    if (journey.selection_note) {
      choice.append(element("div","choice-boarding",journey.selection_note));
      choice.setAttribute("aria-label",choice.getAttribute("aria-label")+". "+journey.selection_note);
    } else if (journey.recommendation_reason==="historical_pickup_risk" && record) {
      choice.append(element("div","choice-boarding","Buses for this option showed up more regularly."));
    } else if (journey.recommendation_reason==="more_frequent_sightings" && record) {
      choice.append(element("div","choice-boarding","A shorter wait on another route looks uncertain. Here, GPS recorded a listed bus within half an hour on "+
        record.days+" of "+record.eligible_days+" similar days."));
    } else if (journey.recommendation_reason==="historical_journey_comparison") {
      const h=journey.platform_comparison;
      choice.append(element("div","choice-boarding","We compared nearby stops using past bus times. Around this hour, this trip typically took an estimated "+duration(h.median_seconds)+" across "+h.days+" of "+h.eligible_days+" similar days, including walks and waits."));
    } else if (journey.recommendation_reason==="shorter_historical_wait") {
      const first=options[0];
      const pickup=trip=>trip.legs.find(leg=>leg.mode==="bus");
      const waitAtStop=trip=>(Date.parse(pickup(trip).departure)-Date.parse(trip.departure))/1000-trip.access_walk_seconds;
      choice.append(element("div","choice-boarding","Compare the first wait here ("+waitDuration(waitAtStop(journey))+
        ") with "+waitDuration(waitAtStop(first))+" on the recommended route. Open each journey to see waits on slower days."));
    } else if (journey.recommendation_reason==="better_supported_pickup") {
      choice.append(element("div","choice-boarding","Recommended because there is better evidence for when the first bus will reach your stop."));
    } else if (journey.recommendation_reason==="earlier_with_history") {
      const history=journey.reliability;
      choice.append(element("div","choice-boarding","Earlier arrival. We could estimate every pickup from bus records on "+history.witnessed_days+" of "+history.eligible_days+" similar days."));
    }
    if (buses.length && [journey.legs[0], journey.legs.at(-1)].some(leg=>leg.mode==="walk" && leg.distance_m>1100)) {
      const approach = "Longer walk · " + duration(journey.access_walk_seconds) + " to the bus · " +
        duration(journey.egress_walk_seconds) + " after getting off";
      choice.append(element("div","choice-tradeoff",approach));
      choice.setAttribute("aria-label",choice.getAttribute("aria-label")+", "+approach);
    }
    let tradeoff="";
    if (index===policy?.less_walking_index) {
      tradeoff="Less walking";
    } else if (index===policy?.faster_index) {
      tradeoff=policy.time_saved_seconds===0?"Same arrival":"Arrives "+duration(policy.time_saved_seconds)+" sooner";
      tradeoff+=" · "+duration(policy.extra_walk_seconds)+" more walking";
    }
    if (tradeoff) {
      choice.append(element("div","choice-tradeoff",tradeoff));
      choice.setAttribute("aria-label",choice.getAttribute("aria-label")+", "+tradeoff);
    }
    if (buses.length) {
      const basis=[boardingBasis(buses[0].boarding_estimate?.source || buses[0].calls?.[0]?.source),departureStatus(buses[0].origin_departure)].filter(Boolean).join(" · ");
      choice.append(element("div","choice-boarding",delay?delay.scenario:(outlook || forecast?"Planned pickup "+arrivalText(journey.departure,buses[0].departure):boardingTimeText(buses[0],timeText(buses[0].departure),true))+
        " · "+waitDuration(journey.wait_seconds)+" total wait · "+duration(journey.walk_seconds)+" on foot"));
      if (pickupNote) {
        const waitNote=element("div","choice-boarding",pickupNote);
        waitNote.dataset.pickupOutlook="true";
        choice.append(waitNote);
      }
      if (basis) {
        choice.append(element("div","choice-boarding",basis));
        choice.setAttribute("aria-label",choice.getAttribute("aria-label")+", "+basis);
      }
    }
    const others=buses[0]?.same_platform_services?.length;
    if (others) choice.append(element("div","choice-boarding",others+" other direct "+(others===1?"line serves":"lines serve")+" both stops"));
    (index<primary?box:more).append(choice);
  });
  if (more.children.length>1) {
    summary.textContent="More options ("+(more.children.length-1)+")";
    box.append(more);
  }
}
// Only send the two endpoints to the external map if the passenger asks.
function checkWalk(label, from, to) {
  return button(label,"text-btn check-walk",()=>{
    const params=new URLSearchParams({
      api:"1",travelmode:"walking",origin:from.lat+","+from.lon,destination:to.lat+","+to.lon
    });
    window.open("https://www.google.com/maps/dir/?"+params,"_blank","noopener,noreferrer");
  });
}
function walkChecks(...checks) {
  const box=element("div","walk-checks");
  box.append(element("p","boarding-context","Check the walk in Google Maps. Opening a link shares the two points with Google."),...checks);
  return box;
}
function nearbyStopService() {
  const box=$("stop-service"), example=ui.data?.nearby_stop_service;
  box.replaceChildren();
  box.hidden=!example;
  if (!example) return;
  const first=example.legs[0], last=example.legs.at(-1);
  const heading=element("h3",null,"A bus option between nearby stops");
  heading.id="stop-service-title";
  const clock=t=>arrivalText(ui.data.departure,t);
  box.append(heading,element("p","boarding-context","If you can get to "+first.from.name+
    " (stop "+first.from.id+") by "+clock(example.ready_at)+", this service may help. Check both ends yourself. "+
    "The first stop is "+distanceText(example.origin_gap_m)+" from your start. The last is "+
    distanceText(example.destination_gap_m)+" from your destination. Both distances are in a straight line."));
  const list=element("ol","platform-services");
  for (const leg of example.legs) {
    if (leg.mode==="bus") list.append(element("li",null,leg.route+" from "+leg.from.name+" around "+
      clock(leg.departure)+" to "+leg.to.name+" around "+clock(leg.arrival)+"."));
    if (leg.mode==="walk") list.append(element("li",null,"Walk "+duration(leg.seconds)+" to "+leg.to.name+
      ". "+pedestrianAccessNote(leg)));
    if (leg.mode==="wait") list.append(element("li",null,"Allow "+waitDuration(leg.seconds)+" to change buses."));
  }
  box.append(list,element("p","boarding-context","Times are estimates at bus stops. We could not plan the full trip to your destination."));
  const checks=[];
  if (example.origin_gap_m) checks.push(checkWalk("Walk to "+first.from.name,ui.data.origin,first.from));
  if (example.destination_gap_m) checks.push(checkWalk("Walk from "+last.to.name,last.to,ui.data.destination));
  if (checks.length) box.append(walkChecks(...checks));
  box.append(button("Use these stops in a new search","text-btn",()=>{
    setPoint("origin",first.from);
    setPoint("destination",last.to);
    $("depart").value=example.ready_at.slice(0,16);
    markReplay();
    $("depart").focus();
    $("depart").scrollIntoView({block:"center",behavior:reducedMotion?"instant":"smooth"});
    showMessage("Set the time you expect to reach "+first.from.name+", then choose Find journeys.");
  }));
}

function nearbyAlightingChoice() {
  nearbyStopService();
  const box=$("nearby-alighting"), option=ui.data?.nearby_alighting_option;
  box.replaceChildren();
  box.hidden=!option;
  if (box.hidden) return;
  const {journey, alighting_stop:stop, destination, straight_line_distance_m:distance, estimated_walk:walk}=option;
  const sameName=stop.name===destination.name && stop.id!==destination.id;
  const stopLabel=sameName && stop.id?stop.name+" (stop "+stop.id+")":stop.name;
  const destinationLabel=sameName && destination.id?destination.name+" (stop "+destination.id+")":destination.name;
  const heading=element("h3",null,(option.final_walk_budget_seconds?"Direct bus to ":"Bus to ")+stopLabel);
  heading.id="nearby-alighting-title";
  heading.tabIndex=-1;
  box.append(heading,element("p","boarding-context",
    "Estimated arrival at this stop: "+arrivalText(journey.departure,journey.arrival)+" ("+duration(journey.duration_seconds)+" from your start)."));
  const steps=element("ol","platform-services");
  for (const leg of journey.legs) {
    if (leg.mode==="bus") {
      steps.append(element("li",null,leg.from.name+" → "+leg.to.name+". "+boardingTimeText(leg,arrivalText(journey.departure,leg.departure))+"."));
    } else if (leg.mode==="walk" && leg.seconds>0) {
      steps.append(element("li",null,"Walk "+duration(leg.seconds)+" to "+leg.to.name+"."));
    } else if (leg.mode==="wait" && leg.seconds>0) {
      steps.append(element("li",null,"Allow "+waitDuration(leg.seconds)+" to wait at "+leg.from.name+"."));
    }
  }
  box.append(steps);
  if (option.final_walk_budget_seconds) {
    const seconds=option.final_walk_budget_seconds;
    const budget=Math.floor(seconds/60)+" min "+(seconds%60)+" sec";
    box.append(element("p","boarding-guidance","Check the last walk. If it takes less than "+budget+", this bus could get you there before the earliest complete journey above."));
  }
  const separation=destinationLabel+" is "+distanceText(distance)+" from this stop in a straight line.";
  if (walk) {
    const finish=new Date(Date.parse(journey.arrival)+walk.seconds*1000).toISOString();
    box.append(element("p","boarding-guidance","Estimated final walk: about "+duration(walk.seconds)+
      " ("+distanceText(walk.distance_m)+"). If this walking route is usable, you could reach "+
      destinationLabel+" around "+arrivalText(journey.departure,finish)+"."),
      element("p","boarding-context",separation+" Walking estimate: "+sourceName(walk.source)+". "+walk.warning));
  } else {
    box.append(element("p","boarding-context",separation+" Atlas could not map the last walk within your walking limit."));
  }
  box.append(walkChecks(checkWalk("Walk from "+stopLabel+" to "+destinationLabel,stop,destination)));
}
function walkingChoice() {
  const box=$("walking-option"), walk=ui.data?.walking_alternative;
  box.hidden=!walk;
  box.replaceChildren();
  if (!walk) return;
  const action=button("","walking-choice",selectWalk);
  action.setAttribute("aria-pressed","false");
  action.setAttribute("aria-label","Show walking route, "+duration(walk.seconds)+", "+distanceText(walk.distance_m));
  const top=element("div","choice-top"), title=element("span","walking-title");
  title.append(icon("walk"),"Walk all the way");
  top.append(title,element("span","choice-duration",duration(walk.seconds)));
  action.append(top,element("p",null,distanceText(walk.distance_m)+" · Arrive "+arrivalText(walk.departure,walk.arrival)));
  const faster=Number.isFinite(walk.time_saved_seconds);
  const difference=faster?duration(walk.time_saved_seconds)+" faster than the quickest bus option":"Mapped walking route";
  const comparison=element("small",null,difference);
  comparison.id="walking-comparison";
  action.append(comparison);
  action.setAttribute("aria-describedby",comparison.id);
  if (walk.includes_arterial_without_mapped_sidewalk) {
    const caution=element("small","walking-caution","Includes a road with no mapped sidewalk.");
    caution.id="walking-caution";
    action.append(caution);
    action.setAttribute("aria-describedby",comparison.id+" "+caution.id);
  }
  box.append(action);
}
function selectWalk() {
  const walk=ui.data?.walking_alternative;
  if (!walk) return;
  ui.selected=-1;
  setBoardingPressed(null);
  $("alternatives").querySelectorAll(".journey-choice").forEach(choice=>choice.setAttribute("aria-pressed","false"));
  $("walking-option").querySelector("button")?.setAttribute("aria-pressed","true");
  showRoute({kind:"walk_only",legs:[walk],arrival:walk.arrival,departure:walk.departure,duration_seconds:walk.seconds});
  const panel=element("div","details-card walking-details");
  panel.append(element("h3",null,"Walking directions"));
  panel.append(element("p","walk-endpoints",walk.from.name+" → "+walk.to.name));
  panel.append(element("p",null,"Leave "+timeText(walk.departure)+" · Arrive "+arrivalText(walk.departure,walk.arrival)+" IST"));
  panel.append(element("p",null,distanceText(walk.distance_m)+" on the mapped pedestrian network · "+
    duration(walk.seconds)+" at an assumed ordinary pace of "+walk.assumed_pace_m_s+" m/s, including modelled crossing delays."));
  if (walk.includes_arterial_without_mapped_sidewalk) {
    panel.append(element("p","walk-footnote","Part of this walk follows a road with no mapped sidewalk."));
  }
  const accessNote=pedestrianAccessNote(walk);
  if (accessNote) panel.append(element("p","walk-footnote",accessNote));
  $("details").replaceChildren(panel);
}
function compareLink(container) {
  if (ui.submitted?.replay) return;
  const otherHour=ui.submitted?.depart?.slice(11,16)==="13:00"?8:13;
  const otherClock=String(otherHour).padStart(2,"0")+":00";
  const compare=button("Compare with a"+(otherHour===8?"n ":" ")+otherClock+" departure","text-btn",async () => {
    if (!ui.submitted) return;
    if (comparisonRequest) comparisonRequest.abort();
    comparisonRequest=new AbortController();
    compare.disabled=true;
    response.textContent="Checking the same trip at "+otherClock+" IST…";
    try {
      const data=await getJSON("/journeys",{...ui.submitted,compare_hour:String(otherHour)},comparisonRequest.signal);
      const result=data.comparison;
      response.textContent=result?.fastest_seconds!=null
        ? "Departing at "+otherClock+" takes "+duration(result.fastest_seconds)+(result.arrival?" and arrives at "+timeText(result.arrival):"")+"."
        : "No "+otherClock+" comparison is available for these stops.";
    } catch (error) {
      if (error.name!=="AbortError") response.textContent="Comparison unavailable. Try another departure above.";
    } finally {compare.disabled=false;}
  });
  const response=element("div","compare-result");
  response.setAttribute("role","status");
  container.append(compare,response);
}
function stopSchedule(leg, clock=timeText) {
  const section=element("details","bus-stops");
  const stops=leg.stops || [], calls=leg.calls || [];
  if (calls.length<2 && stops.length<2) return null;
  const count=leg.stop_count ?? Math.max(calls.length,stops.length)-1;
  section.append(element("summary",null,count+" stops"+(calls.length>1?" · times and segments":" · show stops")));
  if (calls.length<2) {
    const list=element("ol");
    stops.forEach(s=>list.append(element("li",null,s.name)));
    section.append(list);
    return section;
  }
  const names=new Map(stops.map(s=>[String(s.id),s.name]));
  const table=element("table","stop-calls");
  const heading=element("thead"), header=element("tr");
  ["Stop","Arrival IST","Prior segment"].forEach(label=>{
    const th=element("th",null,label);
    th.scope="col";
    header.append(th);
  });
  heading.append(header);
  table.append(heading);
  const body=element("tbody");
  let displaysSpeed=false;
  calls.forEach((call,index)=>{
    const tr=element("tr");
    const name=call.name || names.get(String(call.stop_id)) || String(call.stop_id);
    const stop=element("th",null,name);
    stop.scope="row";
    if (call.source) stop.append(element("small","call-source",sourceName(call.source)));
    const clockCell=element("td","call-time",call.arrival?clock(call.arrival):"—");
    if (call.departure && (!index || call.departure!==call.arrival)) {
      clockCell.append(element("small",null,"Dep "+clock(call.departure)));
    }
    const segment=element("td",null,index?segmentTime(call.preceding_segment_seconds):"Board");
    if (index && Number.isFinite(call.estimated_speed_kmh)) {
      segment.append(element("small",null,call.estimated_speed_kmh.toFixed(1)+" km/h"));
      displaysSpeed=true;
    }
    tr.append(stop,clockCell,segment);
    body.append(tr);
  });
  table.append(body);
  section.append(table);
  if (displaysSpeed) section.append(element("p","segment-note","Segment speeds are estimates and include time spent in traffic and at signals."));
  return section;
}
function platformArrival(leg) {
  const panel=element("div","platform-check");
  const asof=ui.data?.issued_asof || ui.data?.departure || ui.submitted?.depart;
  const replay=ui.submitted?.replay;
  const result=element("div","platform-result");
  result.id="platform-result";
  result.setAttribute("role","status");
  const action=button("Check next bus at this stop","text-btn",async ()=>{
    action.disabled=true;
    result.textContent="Checking the next "+leg.route+" at "+leg.from.name+"…";
    try {
      const prediction=await getJSON("/arrivals",{stop:leg.from.id,route:leg.route_id,at:asof,...(replay?{replay}:{})});
      const possible=prediction.possible_boarding;
      const clock=possible || replay?exactTime:timeText;
      const date=new Intl.DateTimeFormat("en-GB",{timeZone:"Asia/Kolkata",day:"numeric",month:"short"}).format(new Date(asof));
      const when=clock(asof)+" IST on "+date;
      const heading=prediction.arrival && Number.isFinite(prediction.wait_seconds)
        ? (possible?"Later ":"Next ")+leg.route+" at "+clock(prediction.arrival)+" · "+waitDuration(prediction.wait_seconds)+" wait"
        : "No arrival estimate available";
      result.replaceChildren(element("p",null,"For a rider already at "+leg.from.name+" at "+when+"."));
      if (possible?.predicted_departure) {
        result.append(element("strong",null,"Possible boarding · "+(possible.route || leg.route)+" forecast at "+exactTime(possible.predicted_departure)),
          element("p",null,possible.note || "The bus may already have left the platform."),
          element("p",null,boardingEvidence(possible)));
      }
      result.append(element("strong",null,heading));
      const gap=prediction.observed_service_gap;
      if (gap && Number.isFinite(gap.gap_seconds)) {
        const observedClock=new Intl.DateTimeFormat("en-GB",{timeZone:"Asia/Kolkata",
          day:"numeric",month:"short",hour:"2-digit",minute:"2-digit",second:"2-digit"});
        result.append(element("strong",null,"Last two tracked buses were "+segmentTime(gap.gap_seconds)+" apart"),
          element("p",null,"GPS saw two "+leg.route+" buses at this platform at "+
            observedClock.format(new Date(gap.previous_observed_at))+" and "+
            observedClock.format(new Date(gap.latest_observed_at))+" IST. Other buses may have passed between them."));
      }
      if (prediction.source || prediction.observed_at) {
        const evidence=[];
        if (prediction.source) evidence.push(sourceName(prediction.source));
        if (prediction.observed_at) {
          const observed=typeof prediction.observed_at==="number"?new Date(prediction.observed_at*1000):prediction.observed_at;
          const observedStop=prediction.observed_stop?.name;
          evidence.push("Observed "+clock(observed)+" IST"+(observedStop?" at "+observedStop:""));
        }
        result.append(element("p",null,evidence.join(" · ")));
      }
      if (prediction.note) result.append(element("p",null,prediction.note));
      const observation=prediction.route_observation;
      if (observation?.direction==="toward_platform" && observation.trip_assignment==="unmatched_start_clock" &&
          observation.observed_stop?.name && Number.isFinite(Date.parse(observation.observed_at))) {
        result.append(element("strong",null,"Bus seen upstream"),
          element("p",null,(observation.route || leg.route)+" was seen at "+observation.observed_stop.name+
            " at "+exactTime(observation.observed_at)+", travelling toward this stop. "+
            "Its timetable trip and arrival time are unconfirmed."));
      }
    } catch(error) {
      result.textContent="Platform arrivals unavailable. "+error.message;
    } finally {action.disabled=false;}
  });
  action.id="check-arrivals";
  action.setAttribute("aria-controls",result.id);
  panel.append(action,result);
  return panel;
}
function beforeWalking(panel,journey) {
  // A forecast cannot see a bus the passenger can already see at the origin.
  // Only offer a listed direct alternative to the very same exit platform.
  const options=ui.data?.journeys || [];
  if (journey!==options[0] || journey.transfers || !journey.access_walk_seconds) return;
  const bus=journey.legs.find(l=>l.mode==="bus");
  if (!bus) return;
  const lines=new Set((bus.boarding_routes || []).map(r=>r.route_id));
  lines.add(bus.route_id);
  for (const [index,other] of options.entries()) {
    if (other.transfers || other.access_walk_seconds!==0) continue;
    const here=other.legs.find(l=>l.mode==="bus");
    if (!here?.boarding_estimate || here.from.id===bus.from.id || here.to.id!==bus.to.id) continue;
    const shared=here.boarding_routes.filter(r=>lines.has(r.route_id)).map(r=>r.route);
    if (!shared.length) continue;
    const box=element("section","joint-board before-walk");
    box.append(element("strong",null,"Before you walk to "+bus.from.name),
      element("p",null,"If you’re already at "+here.from.name+", check for "+shared.join(", ")+
        ". If one is boarding for "+here.to.name+", you can take it here."),
      button("See directions from this stop","text-btn",()=>{
        selectJourney(index);
        const title=$("details").querySelector("h3");
        title.tabIndex=-1;
        title.focus();
      }));
    panel.append(box);
    return;
  }
}
function boardingOptions(panel,journey) {
  const index=ui.data?.journeys?.findIndex(j=>j===journey || j.boarding_options?.includes(journey));
  const main=ui.data?.journeys?.[index];
  if (!main?.boarding_options?.length) return;
  const group=element("section","joint-board");
  const last=trip=>trip.legs.filter(l=>l.mode==="bus").at(-1);
  const trips=[main,...main.boarding_options];
  group.append(element("strong",null,"At "+last(main).from.name+", take the first of these buses"),
    element("p",null,"Select your bus to see where to get off and how to walk from there. Times are examples from past journeys."));
  for (const trip of trips) {
    const bus=last(trip);
    const lines=[...new Set(bus.boarding_routes.map(line=>line.route))].join(", ");
    const walk=trip.egress_walk_seconds?"Walk "+waitDuration(trip.egress_walk_seconds):"Destination at this stop";
    const repeated=trips.some(t=>last(t).to.name===bus.to.name && last(t).to.id!==bus.to.id);
    const exit=bus.to.name+(repeated?" (stop "+bus.to.id+")":"");
    const pick=button(lines+" → "+exit+" · "+walk,"joint-line",()=>{
      details(trip);
      showRoute(trip);
      const title=$("details").querySelector("h3");
      title.tabIndex=-1;
      title.focus();
    });
    pick.setAttribute("aria-pressed",String(trip===journey));
    group.append(pick);
  }
  panel.append(group);
}
function otherExitChoices(panel,journey) {
  const choices=ui.data?.other_exits || [];
  if (!choices.length) return;
  const focusHeading=()=>{
    const heading=$("details").querySelector("h3");
    heading.tabIndex=-1;
    heading.focus();
  };
  if (choices.some(option=>option.journey===journey)) {
    panel.append(element("p","boarding-context","You’re viewing a different drop-off stop. The times below cover all listed buses to this stop."),
      button("Back to the recommended journey","exit-directions",()=>{
        selectJourney(0);
        focusHeading();
      }));
    return;
  }
  if (journey!==ui.data.journeys[0]) return;
  const group=element("details","service-list other-exits");
  group.append(element("summary",null,"Other buses from here that stop near your destination"));
  const ready=Date.parse(journey.departure)+journey.access_walk_seconds*1000;
  group.append(element("p","boarding-context","The recommended journey gets you there around "+
    arrivalText(journey.departure,journey.arrival)+". If another bus comes first, board by the time below to arrive about as early. These are estimates including the final walk."));
  for (const option of choices) {
    const trip=option.journey;
    const bus=trip.legs.find(leg=>leg.mode==="bus");
    const lines=bus.boarding_routes.filter(line=>option.additional_route_ids.includes(line.route_id));
    const list=element("div","exit-option");
    list.append(element("strong",null,"Get off at "+bus.to.name),
      element("p","leg-source",trip.egress_walk_seconds
        ?"Then walk "+waitDuration(trip.egress_walk_seconds)+" to your destination."
        :"Your destination is at this stop."));
    for (const line of lines) {
      const by=option.board_by_to_match_arrival?.[line.route_id];
      const advice=!by?"":Date.parse(by)<ready?" · likely to arrive later":
        " · board by "+arrivalText(journey.departure,by);
      list.append(element("div",null,line.route+advice));
    }
    list.append(button("Show directions via "+bus.to.name,"exit-directions",()=>{
      ui.selected=null;
      $("alternatives").querySelectorAll(".journey-choice").forEach(card=>card.setAttribute("aria-pressed","false"));
      details(trip);
      showRoute(trip);
      focusHeading();
    }));
    group.append(list);
  }
  panel.append(group);
}
function connectionDetails(panel,journey) {
  const parent=ui.data?.journeys?.find(j=>j.earlier_journey===journey || j.backup_journey===journey);
  if (!parent && !journey.connection_update) return;
  const target=parent || journey.earlier_journey || journey.backup_journey;
  const note=parent?(parent.backup_journey?"Later connection if you miss the early bus.":"Earlier option. Use it only if you can make the change."):connectionNote(journey);
  panel.append(element("p","boarding-assumption",note));
  if (!target) return;
  const label=(parent?"Back to the main journey":journey.backup_journey?"See the later connection":"See the earlier connection if you catch it")+
    " · arrive "+arrivalText(journey.departure,target.arrival);
  panel.append(button(label,"text-btn",()=>{
    details(target);
    showRoute(target);
    const title=$("details").querySelector("h3");
    title.tabIndex=-1;
    title.focus();
  }));
}
function details(journey) {
  const box=$("details");
  box.replaceChildren();
  if (!journey || sameLocation(journey)) return;
  const panel=element("div","details-card"), stats=element("div","summary-stats");
  const conditional=journey.boarding_status==="only_if_bus_is_present";
  const clock=journey.boardingAlert?exactTime:timeText;
  panel.append(element("h3",null,conditional?"If you board this bus":journey.boardingAlert?"Later bus details":"Journey details"));
  connectionDetails(panel,journey);
  const delay=delayedPickup(journey);
  if (delay) panel.append(element("p","boarding-assumption",delay.reason+" The times below assume the earlier pickup. "+delay.scenario));
  if (conditional) panel.append(element("p","boarding-assumption","This estimate assumes boarding at "+exactTime(journey.boardingAlert.ready_at)+
    " while the bus is still at the platform. Downstream times move "+segmentTime(journey.shift_seconds)+" later, keeping the forecast ride duration."));
  [["walk","Walk",journey.walk_seconds],["clock","Wait",journey.wait_seconds],["bus","Ride",journey.ride_seconds]].forEach(([key,label,value])=>{
    const item=element("span");
    item.append(icon(key),label+" "+(key==="clock"?waitDuration(value):duration(value)));
    stats.append(item);
  });
  beforeWalking(panel,journey);
  boardingOptions(panel,journey);
  panel.append(stats);
  otherExitChoices(panel,journey);
  const evidence=journey.reliability;
  if (evidence?.source==="gps_passage_history") {
    let description="On "+evidence.witnessed_days+" of "+evidence.eligible_days+" comparable days, GPS saw a bus at each place you would board.";
    if (journey.boarding_options?.length) {
      description="The main estimate covers all the buses listed above. On "+evidence.witnessed_days+" of "+evidence.eligible_days+" comparable days, GPS saw a suitable bus at each boarding stop.";
    } else if (ui.data?.journeys?.some(j=>j.boarding_options?.includes(journey))) {
      description="This exit was the one to use on "+evidence.witnessed_days+" of "+evidence.eligible_days+" comparable days when we followed the first suitable bus in the GPS records.";
      if (evidence.witnessed_days===1) description+=" Its times come from just one day.";
    }
    if (Number.isFinite(evidence.cautious_wait_seconds)) description+=" The usual first wait was "+duration(evidence.typical_wait_seconds)+". On at least four in five of those days, a suitable bus appeared within "+duration(evidence.cautious_wait_seconds)+" of reaching the stop.";
    if (evidence.cautious_arrival) description+=" Using the estimated walks and rides, about four in five of those trips would finish by "+arrivalText(journey.departure,evidence.cautious_arrival)+".";
    panel.append(element("p","leg-source",description));
  } else if (evidence?.source==="mixed_boarding_evidence") {
    panel.append(element("p","leg-source","Atlas estimated each boarding separately. Open each bus leg to see which times come from earlier trips, the timetable or a vehicle update."));
  } else if (evidence?.source==="timetable_fallback") {
    panel.append(element("p","leg-source","Too few comparable days had GPS sightings for this journey. Boarding times come from the timetable."));
  }
  const stages=element("dl","walk-stages");
  function walkStage(label,seconds,zero) {
    if (!Number.isFinite(seconds)) return;
    const entry=element("div");
    entry.append(element("dt",null,label),element("dd",null,seconds?duration(seconds):zero));
    stages.append(entry);
  }
  walkStage("To first stop",journey.access_walk_seconds,"At stop");
  if (journey.transfers) walkStage(journey.transfers>1?"All changes":"Between buses",journey.transfer_walk_seconds,journey.transfers>1?"No extra walk":"Same stop");
  walkStage("From last stop",journey.egress_walk_seconds,"At destination");
  if (stages.children.length) panel.append(stages);
  const list=element("ol","legs");
  const firstBus=journey.legs?.find(leg=>leg.mode==="bus");
  (journey.legs || []).forEach(leg => {
    const row=element("li"), marker=element("span","leg-icon "+leg.mode), body=element("div");
    marker.append(icon(leg.mode==="wait"?"clock":leg.mode));
    const header=element("div","leg-title"), start=leg.from?.name || "", end=leg.to?.name || "";
    const title=leg.mode==="bus"?(leg.boarding_routes?.length>3?"Take the first available bus to "+end:
      (leg.boarding_routes?.length>1?"Take the first of ":"Bus ")+busLines(leg)):leg.mode==="wait"?"Wait at "+start:"Walk to "+end;
    const times=journey.boardingAlert?clock(leg.departure)+"–"+clock(leg.arrival):timeRange(leg.departure,leg.arrival);
    header.append(element("span",null,title),element("time",null,times));
    body.append(header);
    const description=leg.mode==="bus"?start+" → "+end:leg.mode==="walk"?"From "+start:"";
    if (description) body.append(element("p","leg-destination",description));
    if (leg.boarding_estimate) {
      body.append(element("p","leg-source","The boarding estimate uses past buses seen at this stop."));
    }
    if (leg.confirm_exit_stop) {
      body.append(element("p","leg-source","Some buses on "+leg.route+" take a different route. Before boarding, check that this bus stops at "+end+"."));
    }
    if (leg.first_bus_forecast) {
      const f=leg.first_bus_forecast;
      body.append(element("p","leg-source","Atlas checked nearby times on "+f.days+" similar days. GPS saw a listed bus within eight hours on "+f.sighted_days+" of those days. Among the checks with a sighting, the typical wait was "+waitDuration(f.wait_seconds)+", giving a pickup around "+arrivalText(journey.departure,f.at)+". GPS can miss buses."));
    } else if (leg.pickup_outlook) {
      const o=leg.pickup_outlook;
      const summary=o.median_at?"In half the checks, GPS had seen one of these buses by about "+arrivalText(journey.legs[0].departure,o.median_at)+" ("+waitDuration(o.median_wait_s)+" after the walk). ":
        "GPS showed a listed line within three hours in fewer than half the cases. ";
      const sparse=o.observed_wait_s!=null?"On the "+o.sighted_days+" dates with a sighting, the typical recorded wait was "+waitDuration(o.observed_wait_s)+". ":"";
      body.append(element("p","leg-source",summary+sparse+"Atlas checked several nearby times on each of "+o.days+" earlier days. GPS can miss buses. Check the destination before boarding."));
    }
    if (leg.check_destination_routes?.length) {
      const alternatives=element("details","service-list");
      alternatives.append(element("summary",null,"Other buses if they stop at "+end));
      alternatives.append(element("p","leg-source","Only some trips serve your stop. Check with the conductor before boarding. The wait above excludes these buses."));
      const list=element("ul","platform-services");
      for (const member of leg.check_destination_routes) {
        const limit=member.board_by_for_connection?" · board by "+clock(member.board_by_for_connection)+" for the change":"";
        list.append(element("li",null,member.route+" towards "+member.towards+" · example at "+clock(member.example_departure)+limit));
      }
      alternatives.append(list);
      body.append(alternatives);
    }
    if (leg.boarding_routes?.length>1) {
        if (!leg.boarding_estimate) body.append(element("p","leg-source","Take a listed line if it comes first. The times and vehicle updates shown here are for "+leg.route+"."));
        body.append(element("p","leg-source","These lines serve both stops. The map shows the path for "+leg.route+"."));
        const lines=element("details","service-list");
        lines.append(element("summary",null,"Which buses can I take?"));
        const list=element("ul","platform-services");
        for (const member of leg.boarding_routes) {
          const ride=Number.isFinite(member.ride_seconds)?" · about "+duration(member.ride_seconds)+" on board":"";
          const cutoff=member.board_by_for_connection?" · board by "+clock(member.board_by_for_connection)+" for this change":"";
          list.append(element("li",null,member.route+ride+cutoff));
        }
        lines.append(list);
        body.append(lines);
    }
    const meta=[leg.mode==="wait"?waitDuration(leg.seconds):duration(leg.seconds)];
    if (leg.distance_m>0) meta.push(leg.distance_m<1000?Math.round(leg.distance_m)+" m":(leg.distance_m/1000).toFixed(1)+" km");
    if (leg.source) meta.push(sourceName(leg.source));
    if (leg.geometry_source==="ordered_stops") meta.push("Approximate path between stops");
    body.append(element("p","leg-source",meta.join(" · ")));
    if (leg.boarding_position) body.append(element("p","leg-source",boardingObservation(leg.boarding_position)));
    if (leg.mode==="bus") {
      const departure=departureDetails(leg.origin_departure);
      if (departure) body.append(departure);
    }
    if (leg.includes_arterial_without_mapped_sidewalk) {
      body.append(element("p","leg-source","Part of this walk follows a road with no mapped sidewalk."));
    }
    if (leg.mode==="walk") {
      const accessNote=pedestrianAccessNote(leg);
      if (accessNote) body.append(element("p","leg-source",accessNote));
      if (leg.estimated) {
        body.append(element("p","leg-source","Estimated walk. Atlas adds 30% to the straight-line distance and allows 4.5 km/h on foot. No street directions are available for this part."));
        body.append(walkChecks(checkWalk("Check this walk",leg.from,leg.to)));
      }
    }
    if (leg===firstBus && leg.from?.id && leg.route_id && !leg.boarding_estimate) body.append(platformArrival(leg));
    if (leg.mode==="bus" && leg!==firstBus && leg.from?.id && !journey.boardingAlert) {
      const restartAt=fromTime=>{
        // The passenger is at the transfer platform. Never charge the first
        // walk again or change an archived search to today's date.
        const missed=Date.parse(leg.departure), now=Date.now();
        const active=!ui.submitted?.replay && now>=Date.parse(journey.departure) &&
          now<=Date.parse(journey.arrival)+4*3600000;
        const next=Math.max(fromTime,missed+1000,active?Math.ceil(now/1000)*1000:0);
        setPoint("origin",leg.from);
        setPoint("destination",ui.data.destination);
        $("depart").value=new Date(next+330*60000).toISOString().slice(0,19);
        searchJourney(true);
      };
      const risk=journey.transfer_risk?.find(r=>r.departure===leg.departure && r.route===leg.route);
      if (risk) {
        const gap=risk.eligible_days-risk.checked_days;
        let text=risk.probability==null
          ? "We have too few comparable days to estimate this change."
          : "We estimate you could have reached "+leg.from.name+" by "+arrivalText(journey.departure,leg.departure)+" on "+risk.on_time_days+" of "+risk.checked_days+" past days with usable GPS ("+Math.round(100*risk.probability)+"%). We allow time for the ride, the walk and the change. This estimate can be optimistic. Either bus could run early or late.";
        if (gap) text+=" We lacked enough records for "+gap+" other "+(gap===1?"day.":"days.");
        if (risk.recovery_days) {
          text+=" On "+risk.recovery_days+(risk.recovery_days===1?" late day":" late days")+
            ", GPS showed another listed bus after you could have reached the stop. "+
            (risk.recovery_days===1?"It was about ":"On average that was about ")+
            Math.round(risk.recovery_delay_seconds/60)+" minutes after the departure shown.";
        }
        body.append(element("p","boarding-assumption transfer-history",text));
        if (risk.late_ready_at) {
          const at=arrivalText(journey.departure,risk.late_ready_at);
          body.append(element("p","leg-source","If you arrive late, try a new search from this stop. The example time comes from days when the change was too tight."),
            button("Check buses from "+leg.from.name+" at "+at,"text-btn late-search",()=>restartAt(Date.parse(risk.late_ready_at))));
        }
      }
      const retry=button("Missed this bus? Find another","text-btn missed-bus",()=>restartAt(0));
      body.append(retry,element("p","leg-source","Already at "+leg.from.name+"? This starts a new search from that stop after the departure shown."));
    }
    if (leg===firstBus && !conditional && !leg.boarding_estimate && journey.access_walk_seconds>0) {
      const margin=Math.round((Date.parse(leg.departure)-Date.parse(journey.departure))/1000)-journey.access_walk_seconds;
      if (margin>=0 && margin<=60) {
        body.append(element("p","boarding-assumption",margin===0
          ?"The walk and bus are estimated to arrive at the same time. You may miss this bus."
          :"Tight connection: the bus is due "+segmentTime(margin)+" after your estimated walk to this stop."));
      }
    }
    if (leg.same_platform_services?.length && !leg.boarding_estimate) {
      const sameStops=element("details","service-list");
      const chosen={route:leg.route, departure_at:leg.departure, alight_at:leg.arrival,
        departure_source:leg.calls?.[0]?.source, boarding_position:leg.boarding_position};
      const departures=[chosen,...leg.same_platform_services].sort((a,b)=>
        Date.parse(a.departure_at)-Date.parse(b.departure_at) || Date.parse(a.alight_at)-Date.parse(b.alight_at));
      sameStops.append(element("summary",null,"Departures from this platform to "+leg.to.name),
        element("p","leg-source","All these lines serve both stops. They are listed by estimated boarding time. Journey choices above are ordered by arrival at your destination."),
        serviceRows(departures,journey.departure));
      body.append(sameStops);
    }
    const schedule=leg.mode==="bus" && !leg.boarding_estimate ? stopSchedule(leg,clock) : null;
    if (schedule) body.append(schedule);
    else if (leg.stop_count && !(leg.boarding_routes?.length>1)) body.append(element("p","leg-source",leg.stop_count+" stops"));
    row.append(marker,body);
    list.append(row);
  });
  panel.append(list);
  compareLink(panel);
  box.append(panel);
}
function serviceRows(services,reference) {
  const list=element("ul","platform-services");
  for (const service of services) {
    const row=element("li",null);
    row.append(element("strong",null,service.route+" · "+arrivalText(reference,service.departure_at)),
      element("span",null," → "+(service.alighting_stop?service.alighting_stop.name+" ":"")+arrivalText(reference,service.alight_at)),
      element("small","leg-source",[boardingBasis(service.departure_source),
        boardingObservation(service.boarding_position)].filter(Boolean).join(". ")));
    if (service.destination_at) {
      row.append(element("small","leg-source","If you catch it, arrive at your destination around "+
        arrivalText(reference,service.destination_at)+" including "+duration(service.egress_walk_seconds)+" on foot at the end."));
    }
    list.append(row);
  }
  return list;
}
function planFromStopButton(stop, readyAt) {
  return button(readyAt?"Search from here at "+arrivalText(ui.data.departure,readyAt):"Plan from this stop","text-btn",()=>{
    setPoint("origin",stop);
    if (readyAt) {
      // The API gives Delhi local time with its offset. Keep it even if the
      // phone is in another timezone, or the walk crosses midnight.
      $("depart").value=readyAt.slice(0,19);
      searchJourney(true);
      return;
    }
    $("depart").focus();
    $("depart").scrollIntoView({block:"center",behavior:reducedMotion?"instant":"smooth"});
    showMessage("Set the time you expect to be at "+stop.name+", then choose Find journeys.");
  });
}
function earlierBoardingChoices() {
  const panel=$("earlier-departures"), list=$("earlier-departure-list");
  const services=ui.data?.earlier_boarding_options || [];
  list.replaceChildren();
  panel.open=false;
  panel.hidden=!services.length;
  if (!services.length) return;
  list.append(element("p","boarding-context","These direct buses are due before your walk ends. Consider one if you can get to its boarding stop in time."));
  const groups=new Map();
  for (const service of services) {
    const id=service.boarding_stop.id;
    if (!groups.has(id)) groups.set(id,[]);
    groups.get(id).push(service);
  }
  for (const departures of groups.values()) {
    const first=departures[0], stop=first.boarding_stop;
    const showSeconds=departures.some(service=>service.seconds_before_walk_ready<60);
    const group=element("div","nearby-stop");
    group.append(element("strong",null,stop.name),
      element("p","leg-source","Walking "+distanceText(first.access_walk_distance_m)+
        " gets you here around "+arrivalText(ui.data.departure,first.walk_ready_at,showSeconds)+"."));
    const rows=element("ul","platform-services");
    for (const service of departures) {
      const row=element("li");
      row.append(element("strong",null,service.route+" · due "+arrivalText(ui.data.departure,service.departure_at,showSeconds)),
        element("small",null,"Get off at "+service.alighting_stop.name+" at "+arrivalText(ui.data.departure,service.alight_at)+
          (service.egress_walk_seconds?" · "+duration(service.egress_walk_seconds)+" walk to destination":"")),
        element("small","leg-source",boardingBasis(service.departure_source)));
      rows.append(row);
    }
    group.append(rows,planFromStopButton(stop));
    list.append(group);
  }
}
function nearbyDirectChoices() {
  const starts=$("other-starts"), stops=ui.data?.other_starting_stops || [];
  starts.replaceChildren();
  starts.hidden=!stops.length;
  if (stops.length) {
    const group=element("details","service-list");
    group.append(element("summary",null,"Nearby stops without walking directions ("+stops.length+")"),
      element("p","boarding-context","Where you see a walking time, Atlas already checked buses from that stop. Allow extra time if you need a detour. A separate search from the stop starts after the walk."));
    for (const {stop,straight_line_m,walk_seconds,distance_m,ready_at,warning} of stops) {
      const row=element("div","nearby-stop");
      row.append(element("strong",null,stop.name+" · stop "+stop.id),
        element("p","leg-source",ready_at?
          "About "+duration(walk_seconds)+" on foot ("+distanceText(distance_m)+"). "+warning:
          distanceText(straight_line_m)+" in a straight line. No walk within the selected limits."));
      if (ready_at) row.append(planFromStopButton(stop,ready_at));
      group.append(row);
    }
    starts.append(group);
  }
  const panel=$("nearby-direct");
  const options=ui.data?.direct_from_nearby_platforms || [];
  panel.replaceChildren();
  panel.hidden=options.length===0;
  if (!options.length) return;

  const details=element("details","service-list");
  const n=new Set(options.map(service=>service.boarding_stop.id)).size;
  details.append(element("summary",null,"Other direct buses if you can reach "+(n===1?"this stop":("one of "+n+" stops"))),
    element("p","boarding-context","Atlas could not find a mapped walk to these stops within your limit. The distance is measured in a straight line. Check the route and crossings yourself. Use the bus time to decide whether you can get there."));
  panel.append(details);
  const groups=new Map();
  for (const service of options) {
    const id=service.boarding_stop.id;
    if (!groups.has(id)) groups.set(id,[]);
    groups.get(id).push(service);
  }
  for (const services of groups.values()) {
    const {boarding_stop:stop,straight_line_to_board_m:separation}=services[0];
    const group=element("div","nearby-stop");
    group.append(element("strong",null,stop.name),
      element("p","leg-source",distanceText(separation)+" straight-line distance from your start"));
    group.append(serviceRows(services.slice(0,3),ui.data.departure));
    if (services.length>3) {
      const more=element("details","service-list");
      more.append(element("summary",null,"Show "+(services.length-3)+" more departures"),
        serviceRows(services.slice(3),ui.data.departure));
      group.append(more);
    }
    group.append(planFromStopButton(stop));
    details.append(group);
  }
}
function selectJourney(index) {
  ui.selected=index;
  setBoardingPressed(null);
  const option=ui.data?.journeys?.[index];
  $("walking-option").querySelector("button")?.setAttribute("aria-pressed","false");
  $("alternatives").querySelectorAll(".journey-choice").forEach(b=>b.setAttribute("aria-pressed",String(Number(b.dataset.index)===index)));
  details(option);
  showRoute(option);
}
const firstChoiceMarginSeconds = 30;
function hasBoardingChoice(alert) {
  const itinerary=alert?.conditional_itinerary;
  return alert?.source==="live" && alert.catchable===false &&
      Number.isInteger(alert.seconds_before_ready) && alert.seconds_before_ready>0 && alert.seconds_before_ready<=60 &&
      alert.fallback_itinerary?.legs?.some(leg=>leg.mode==="bus") &&
      itinerary?.boarding_status==="only_if_bus_is_present" && itinerary.legs?.some(leg=>leg.mode==="bus") &&
      [alert.predicted_departure,alert.ready_at,itinerary.arrival].every(stamp=>Number.isFinite(Date.parse(stamp)));
}
function showConditionalFirst(alert) {
  return alert && alert.seconds_before_ready<=firstChoiceMarginSeconds &&
    alert.access_walk_seconds===0 && alert.vehicle_approaching===true;
}
function actionableBoarding(alerts) {
  const valid=(alerts || []).filter(hasBoardingChoice);
  valid.sort((a,b)=>{
    const aExtended=a.seconds_before_ready>firstChoiceMarginSeconds, bExtended=b.seconds_before_ready>firstChoiceMarginSeconds;
    if (aExtended!==bExtended) return aExtended?1:-1;
    return Date.parse(a.conditional_itinerary.arrival)-Date.parse(b.conditional_itinerary.arrival);
  });
  return valid[0];
}
function setBoardingPressed(key) {
  for (const choice of $("boarding-options").querySelectorAll("[data-boarding]")) {
    choice.setAttribute("aria-pressed",String(choice.dataset.boarding===key));
  }
}
function selectBoarding(key) {
  const alert=ui.boarding, journey=alert?.[key];
  if (!journey) return;
  ui.selected=null;
  $("alternatives").querySelectorAll(".journey-choice").forEach(choice=>choice.setAttribute("aria-pressed","false"));
  $("walking-option").querySelector("button")?.setAttribute("aria-pressed","false");
  setBoardingPressed(key);
  const selected={...journey,boardingAlert:alert};
  details(selected);
  showRoute(selected);
}
function boardingEvidence(alert) {
  const age=alert.gps_age_seconds;
  if (!Number.isInteger(age) || age<0) return "No recent GPS location could be matched to this bus.";
  const when=age===0?"at the time of this request":age+" second"+(age===1?"":"s")+" before this request";
  if (alert.vehicle_approaching===true) {
    return "The last two GPS fixes showed the bus moving toward this stop. The latest fix was "+when+".";
  }
  return "The last bus location was recorded "+when+". Its approach to this stop is unconfirmed.";
}
function boardingChoices() {
  const panel=$("boarding-options"), alert=ui.boarding;
  panel.hidden=!alert;
  panel.replaceChildren();
  if (!alert) return;
  const route=alert.route || "Bus", platform=alert.platform?.name || "the platform";
  const title=element("h3",null,route+" may still be boarding");
  const gap=alert.seconds_before_ready;
  const access=alert.access_walk_seconds;
  const intro=element("p","boarding-context");
  intro.append("The forecast put departure from "+platform+" at ",element("strong",null,exactTime(alert.predicted_departure)),". ");
  if (access>0) {
    const walk=alert.conditional_itinerary.legs.find(leg=>leg.mode==="walk");
    const length=walk?.distance_m>0?distanceText(walk.distance_m)+", ":"";
    intro.append("Your "+length+segmentTime(access)+" walk to the stop puts you there at ");
  } else {
    intro.append("You’re at this stop at ");
  }
  intro.append(element("strong",null,exactTime(alert.ready_at)),", "+gap+" second"+(gap===1?"":"s")+" later. The bus may already have left.");
  intro.append(" "+boardingEvidence(alert));
  const guidance=element("p","boarding-guidance","Board only if you see the bus taking passengers. If it has left, use the later option.");
  panel.append(title,intro,guidance);
  const cards=[["conditional_itinerary","If it’s still boarding"],["fallback_itinerary","If it has left"]];
  if (!showConditionalFirst(alert)) cards.reverse();
  for (const [key,label] of cards) {
    const journey=alert[key], bus=journey?.legs?.find(leg=>leg.mode==="bus");
    if (!bus) continue;
    const conditional=key==="conditional_itinerary";
    const card=button("","boarding-choice",()=>selectBoarding(key));
    card.dataset.boarding=key;
    card.setAttribute("aria-pressed","false");
    card.setAttribute("aria-controls","details map-section");
    const header=element("span","boarding-row-head");
    header.append(element("span",null,label),element("span","boarding-select"));
    header.lastChild.setAttribute("aria-hidden","true");
    const arrival=element("span","boarding-arrival");
    arrival.append("Arrive ",element("strong",null,exactTime(journey.arrival)));
    const name=journey.egress_walk_seconds?ui.data.destination?.name:journey.legs.filter(leg=>leg.mode==="bus").at(-1)?.to?.name;
    if (name) arrival.append(element("small",null,name));
    const dep=conditional?alert.predicted_departure:bus.departure;
    const boardSource=bus.calls?.[0]?.source || journey.legs.find(leg=>leg.mode==="wait")?.source;
    card.append(header,arrival,element("span","boarding-sub",bus.route+(conditional?" forecast at ":" departs at ")+exactTime(dep)+
      (conditional || !boardSource?"":" · "+sourceName(boardSource))));
    panel.append(card);
  }
  const mapLink=button("View selected route on map","text-btn boarding-map",()=>{
    $("map").focus({preventScroll:true});
    $("map-section").scrollIntoView({block:"center",behavior:reducedMotion?"instant":"smooth"});
  });
  mapLink.prepend(icon("map"));
  panel.append(mapLink);
}
function showWarnings(warnings) {
  const section=$("notes"), list=section.querySelector("ul");
  list.replaceChildren();
  const valid=[...new Set((warnings || []).filter(Boolean))];
  const platformNotes = valid.filter(note => note.startsWith("Several platforms share"));
  $("platform-choice").textContent = platformNotes.join(" ");
  $("platform-choice").hidden = !platformNotes.length;
  const remaining = valid.filter(note => !platformNotes.includes(note));
  remaining.forEach(note=>list.append(element("li",null,note)));
  section.hidden=!remaining.length;
}
function showBoardingAlerts(alerts) {
  const panel=$("boarding-alerts");
  panel.replaceChildren();
  const notices=(Array.isArray(alerts)?alerts:[]).filter(alert=>
    alert!==ui.boarding && alert?.catchable===false && alert.source==="live" && typeof alert.message==="string" && alert.message.trim());
  if (!notices.length) return;
  const heading=element("h3");
  heading.append(icon("clock"),notices.length===1?"Possible missed departure":"Possible missed departures");
  panel.append(heading);
  for (const alert of notices) {
    panel.append(element("p",null,alert.message.trim()));
    if (hasBoardingChoice(alert)) {
      panel.append(button("Inspect "+alert.route+" and its later option","text-btn",()=>{
        ui.boarding=alert;
        boardingChoices();
        selectBoarding("conditional_itinerary");
        showBoardingAlerts(alerts);
        $("boarding-options").querySelector('[data-boarding="conditional_itinerary"]').focus();
      }));
    }
  }
}
async function searchJourney(submittedByRider=false) {
  if (submittedByRider && $("use-location").disabled) resetLocationRequest();
  const from=endpointValue("origin"), to=endpointValue("destination"), depart=$("depart").value;
  if (!from || !to || !depart) {
    const name=!from?"origin":!to?"destination":"depart";
    $(name).setAttribute("aria-invalid","true");
    $(name).focus();
    showMessage("Enter both places and an India Standard Time departure.",true);
    return;
  }
  const params={from,to,depart:depart+(depart.length===16?":00":"")+"+05:30",preference:$("route-order").value,limit:"5"};
  params.max_transfers=$("max-transfers").value;
  params.max_walk_m=$("walk-limit").value;
  params.allow_estimated_walks=String($("estimated-walks").checked);
  if (opens502Replay && depart>="2026-11-21T01:17" && depart<="2026-11-21T01:30") params.replay="nov21";
  return requestJourneys(params,submittedByRider);
}
async function requestJourneys(params,submittedByRider=false) {
  cancelPick();
  if (comparisonRequest) comparisonRequest.abort();
  const ticket=++ui.request;
  $("route-order").disabled=true;
  ui.data=null; ui.submitted=null; ui.boarding=null;
  choices();walkingChoice();boardingChoices();earlierBoardingChoices();nearbyDirectChoices();nearbyAlightingChoice();details();showWarnings([]);showBoardingAlerts([]);showRoute();resultContext(null);
  $("options").setAttribute("aria-busy","true");
  $("journey-form").querySelector(".submit").disabled=true;
  showMessage("Finding catchable buses and walking connections…");
  try {
    const data=await getJSON("/journeys",params);
    if (ticket!==ui.request) return;
    ui.data=data;ui.submitted=params;ui.selected=0;
    $("route-order-label").hidden=data.journeys?.length===1 && sameLocation(data.journeys[0]);
    ui.boarding=actionableBoarding(data.boarding_alerts);
    choices();walkingChoice();boardingChoices();earlierBoardingChoices();nearbyDirectChoices();nearbyAlightingChoice();
    if (showConditionalFirst(ui.boarding)) selectBoarding("conditional_itinerary");
    else if (ui.boarding && sameBoardingJourney(data.journeys?.[0],ui.boarding.fallback_itinerary)) selectBoarding("fallback_itinerary");
    else if (!data.journeys?.length && data.walking_alternative) selectWalk();
    else if (!data.journeys?.length && data.nearby_alighting_option) {
      showRoute(data.nearby_alighting_option.journey,data.nearby_alighting_option.alighting_stop);
    }
    else selectJourney(0);
    showWarnings(data.warnings);showBoardingAlerts(data.boarding_alerts);resultContext(params.depart);
    if (!data.journeys?.length && !ui.boarding && data.nearby_alighting_option) {
      showMessage(data.nearby_alighting_option.estimated_walk?
        "This bus gets you close. Check the estimated final walk below.":
        "This bus gets you part of the way. The final walk is unverified.");
    } else if (!data.journeys?.length && !ui.boarding && data.nearby_stop_service) {
      showMessage("Check the nearby bus option below. You’ll need to arrange how to reach the first stop and leave the last one.");
    } else if (!data.journeys?.length && !ui.boarding && data.direct_from_nearby_platforms?.length) {
      showMessage("The planner could not map a complete bus journey from your start. Nearby departures are listed below.");
    } else if (!data.journeys?.length && !ui.boarding && data.earlier_boarding_options?.length) {
      showMessage("The earlier departures below require reaching the boarding stop sooner than the estimated walk.");
    } else if (!data.journeys?.length && !ui.boarding) {
      const note=data.warnings?.[0];
      showMessage((note || "No bus journey found.")+(data.walking_alternative?"":" Try a different departure or a nearby stop."));
    } else if (sameLocation(data.journeys?.[0])) {
      showMessage("You’re already at your destination.");
    } else showMessage("");
  } catch(error) {
    if (ticket===ui.request) {
      $("route-order-label").hidden=true;
      showMessage("Journey search unavailable. "+error.message,true);
    }
  } finally {
    if (ticket===ui.request) {
      $("options").removeAttribute("aria-busy");
      $("route-order").disabled=false;
      $("journey-form").querySelector(".submit").disabled=false;
      if ((submittedByRider || (opens502Replay && ui.boarding)) && window.innerWidth<=700) viewOptions();
    }
  }
}
async function loadStatus() {
  const panel=$("feed-panel");
  try {
    const data=await getJSON("/status");
    const state=String(data.live?.state || "unavailable").toLowerCase();
    const live=["active","live","fresh","available","online"].includes(state);
    $("feed-text").textContent=live?"Live feed available":state==="stale"?"Live feed delayed":
      state==="fresh_no_match"?"No matched live trips":"Live feed offline";
    $("feed-short").textContent=live?"Live GPS":state==="stale"?"GPS delayed":state==="fresh_no_match"?"No live match":"GPS offline";
    $("feed-toggle").setAttribute("aria-label","Current feed status. "+$("feed-text").textContent);
    document.querySelector(".status-dot").classList.toggle("online",live);
    panel.replaceChildren(element("strong",null,"Current feed status"),element("p",null,
      "Delhi bus timetable"+(data.feed_version?" · "+data.feed_version:"")+". "+
      (live?"Current service updates are available. Each journey leg shows the data used for its departure time.":
        "You can still plan a journey using the timetable and past bus travel times.")));
    if (data.live?.timestamp) {
      const observed = new Date(data.live.timestamp*1000).toLocaleString("en-GB",{
        timeZone:"Asia/Kolkata",day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"});
      panel.append(element("small","feed-time","Feed timestamp "+observed+" IST · "+(data.live.matched_stop_updates??0).toLocaleString("en-IN")+" matched stop predictions."));
    }
  } catch {
    $("feed-text").textContent="Data status unavailable";
    $("feed-short").textContent="Status unknown";
    $("feed-toggle").setAttribute("aria-label","Current feed status unavailable");
    document.querySelector(".status-dot").classList.remove("online");
    panel.replaceChildren(element("p",null,"The planner could not check the local data service."));
  }
}
function initialize() {
  const example=new URLSearchParams(location.search).get("example");
  if (opens502Replay) {
    setPoint("origin",{id:"2383",name:"MMTC / Adhchini Village"});
    setPoint("destination",{id:"2386",name:"T.B. Hospital"});
    $("depart").value="2026-11-21T01:18";
  } else if (example==="aiims") {
    setPoint("origin",{name:"Laxmi Bai Nagar, near AIIMS",lat:28.568914,lon:77.213693});
    setPoint("destination",{name:"Block K, Lajpat Nagar II",lat:28.566610,lon:77.246373});
    $("depart").value="2026-11-22T15:00";
  } else if (example==="akshardham") {
    setPoint("origin",{name:"Near Akshardham",lat:28.611527,lon:77.280685});
    setPoint("destination",{name:"Near National Stadium",lat:28.609146,lon:77.240731});
    $("depart").value="2026-10-31T13:02";
  } else if (example==="ghitorni") {
    setPoint("origin",{name:"Near Vigyan Bhawan",lat:28.610014,lon:77.224892});
    setPoint("destination",{name:"Near Ghitorni",lat:28.493571,lon:77.145714});
    $("depart").value="2026-10-25T09:22";
  } else if (example==="rohini-evening") {
    setPoint("origin",{name:"Rohini Sector 22",lat:28.71815,lon:77.06380});
    setPoint("destination",{name:"Near Azadpur Terminal",lat:28.70700,lon:77.17890});
    $("depart").value="2026-11-24T17:30";
  } else if (["vivek", "vivek-inner-circle", "vivek-gate-7"].includes(example)) {
    $("origin").value="Girls School Vivek Vihar";
    if (example==="vivek-inner-circle") {
      setPoint("destination",{name:"Rajiv Chowk, Inner Circle (Block B)",lat:28.632986,lon:77.219374});
    } else if (example==="vivek-gate-7") {
      $("destination").value="Rajiv Chowk Metro Gate 7";
    } else {
      $("destination").value="Rajiv Chowk Metro Station";
    }
    $("depart").value="2026-11-24T10:57";
  }
  for (const id of ["origin","destination"]) {
    enableStopSearch(id);
    $(id+"-map").addEventListener("click",()=>startPick(id));
  }
  $("use-location").addEventListener("click",useCurrentLocation);
  $("swap").addEventListener("click",()=>{
    resetLocationRequest();
    [points.origin,points.destination]=[points.destination,points.origin];
    const a=$("origin"),b=$("destination");
    [a.value,b.value]=[b.value,a.value];
  });
  $("journey-form").addEventListener("submit",e=>{e.preventDefault();searchJourney(true);});
  $("now").addEventListener("click",()=>{$("depart").value=localNow();markReplay();});
  $("replay").addEventListener("click",()=>{$("depart").value=demoDeparture;markReplay();});
  $("depart").addEventListener("input",markReplay);
  $("route-order").addEventListener("change",()=>{
    if (ui.submitted) requestJourneys({...ui.submitted,preference:$("route-order").value});
  });
  $("cancel-pick").addEventListener("click",cancelPick);
  $("fit-map").addEventListener("click",lockMapToRoute);
  $("mobile-results").addEventListener("click",viewOptions);
  const status=$("feed-toggle"), closeStatus=()=>{
    status.setAttribute("aria-expanded","false");$("feed-panel").hidden=true;
  };
  status.addEventListener("click",()=>{
    const open=status.getAttribute("aria-expanded")==="true";
    status.setAttribute("aria-expanded",String(!open));$("feed-panel").hidden=open;
    if (!open) loadStatus();
  });
  document.addEventListener("click",e=>{if (!e.target.closest(".status-wrap")) closeStatus();});
  document.addEventListener("keydown",e=>{if(e.key==="Escape"){closeStatus();cancelPick();}});
  markReplay();
  initializeMap();
  loadStatus();
  setInterval(()=>{if (!document.hidden) loadStatus();},60000);
  searchJourney();
}
initialize();
