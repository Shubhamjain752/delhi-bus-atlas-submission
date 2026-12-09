"""Public JSON contract for the journey planner. Geometry uses latitude, longitude."""
from typing import Annotated, Literal
from datetime import date

from pydantic import AwareDatetime, BaseModel, Field


class Place(BaseModel):
    id: str | None = Field(description="Official GTFS platform ID, or null for a map pin.")
    name: str
    lat: float
    lon: float


class OtherStartingStop(BaseModel):
    stop: Place
    straight_line_m: int
    distance_m: int | None = None
    walk_seconds: int | None = None
    ready_at: AwareDatetime | None = None
    warning: str | None = None


class StopSuggestion(Place):
    via_stop: str | None = Field(default=None, description="A common next stop on routes boarding here. This helps distinguish platforms with the same name.")
    entrance_id: str | None = Field(default=None, description="Named pedestrian entrance identifier for use as a journey endpoint. Only returned when include_entrances=true.")
    street: str | None = Field(default=None, description="Street or landmark at a mapped pedestrian entrance.")


class StopMatches(BaseModel):
    stops: list[StopSuggestion]


class ReplayInfo(BaseModel):
    id: Literal["nov21"]
    received_files: int
    last_receipt: AwareDatetime | None


class BoardingEvidence(BaseModel):
    service_date: date = Field(description="GTFS operating date of this vehicle's stop forecast, in Delhi.")
    gps_age_seconds: int | None = Field(ge=0,description="Seconds since the latest matching vehicle fix available at the request. Null when no fresh, dated physical run could be corroborated.")
    vehicle_approaching: bool = Field(description="Two consecutive GPS observations moved toward the platform on its incoming published shape. The most recent observation was at most 60 seconds old at the request.")


class PossibleBoarding(BoardingEvidence):
    predicted_departure: AwareDatetime
    seconds_before_ready: int
    route: str
    trip_id: str
    fallback_wait_seconds: int
    note: str


class OriginDeparture(BaseModel):
    origin: Place = Field(description="First public boarding stop on this scheduled run.")
    service_date: date
    scheduled_at: AwareDatetime = Field(description="Timetabled departure at the first public stop.")
    as_of: AwareDatetime = Field(description="Latest receipt time allowed in this search.")
    status: Literal["unconfirmed", "at_origin", "seen_in_service", "confirmed_departure"]
    observed_stop: Place | None = None
    observed_at: AwareDatetime | None = None
    received_at: AwareDatetime | None = None
    origin_observed_at: AwareDatetime | None = None
    origin_received_at: AwareDatetime | None = None


class ObservedServiceGap(BaseModel):
    approach_stop_id: str = Field(description="The preceding platform seen on both vehicles' approaches.")
    gap_seconds: int = Field(gt=0, description="Time between the two vehicles' first GPS fixes inside the selected platform area on those passages.")
    window_seconds: int = Field(gt=0, description="Length of the lookback at the time of the request.")
    previous_observed_at: AwareDatetime
    previous_received_at: AwareDatetime
    latest_observed_at: AwareDatetime
    latest_received_at: AwareDatetime


class PlatformEstimate(BaseModel):
    platform: Place
    route_id: str
    route: str
    at: AwareDatetime = Field(description="Time the passenger is assumed to be at this platform.")
    arrival: AwareDatetime | None
    wait_seconds: int | None
    source: str | None
    observed_at: AwareDatetime | None = Field(description="Upstream GPS event used for this estimate, if any.")
    observed_stop: Place | None
    note: str
    possible_boarding: PossibleBoarding | None = None
    observed_service_gap: ObservedServiceGap | None = Field(default=None, description="Interval between two distinct tracked buses at this platform via the same approach. GPS can miss buses. Passenger wait is estimated separately.")
    replay: ReplayInfo | None = None


class StopCall(BaseModel):
    stop_id: str
    arrival: AwareDatetime
    departure: AwareDatetime
    source: str = Field(description="Timing source at this call. A timetable or inferred call can follow a live anchor.")
    preceding_segment_seconds: int | None = Field(description="Previous served stop departure to this arrival. Null at boarding.")
    path_distance_m: int | None = Field(description="Distance along the aligned GTFS shape. Null when unavailable.")
    estimated_speed_kmh: float | None = Field(description="Shape distance divided by predicted segment time. Null for an unreliable or missing distance or interval.")


class Leg(BaseModel):
    start: Place = Field(alias="from")
    end: Place = Field(alias="to")
    departure: AwareDatetime
    arrival: AwareDatetime
    seconds: int
    geometry: list[tuple[float, float]] = Field(description="Ordered [latitude, longitude] pairs in WGS84.")
    source: str


class Walk(Leg):
    mode: Literal["walk"]
    distance_m: int
    estimated: bool | None = Field(default=None, description="Distance estimate only. No mapped path or directions.")
    possible_barrier: bool | None = Field(default=None, description="A crossing or access point may be missing. Arrival depends on finding a usable walk.")
    alternate_snap: bool | None = Field(default=None, description="A second nearby street joined this point to the walking network.")
    warning: str | None = None
    straight_line_m: float | None = None
    detour_factor: float | None = None
    assumed_pace_m_s: float | None = None
    origin_snap_m: float | None = None
    destination_snap_m: float | None = None
    includes_arterial_without_mapped_sidewalk: bool | None = None
    uses_steps: bool | None = Field(default=None, description="The mapped walking path includes steps.")
    inferred_crossing_access_m: int | None = Field(default=None, ge=0, description="Metres of estimated street-level access to a mapped pedestrian crossing. These links have not been checked on foot.")


class WalkingAlternative(Walk):
    assumed_pace_m_s: float
    time_saved_seconds: int | None
    reason: Literal["faster_than_bus", "no_bus_within_limits"]


class Wait(Leg):
    mode: Literal["wait"]
    transfer_buffer_seconds: int = Field(description="Minimum change allowance already included in this wait.")


class BoardingPosition(BaseModel):
    observed_stop_id: str = Field(description="Upstream platform where this dated service was seen.")
    observed_at: AwareDatetime
    received_at: AwareDatetime = Field(description="Local receipt time of the position evidence used.")


class PlatformService(BaseModel):
    route_id: str
    route: str
    trip_id: str
    departure_at: AwareDatetime
    alight_at: AwareDatetime
    departure_source: str
    boarding_position: BoardingPosition | None = None


class BoardingLine(BaseModel):
    route_id: str
    route: str
    ride_seconds: int | None = Field(default=None, ge=0)
    board_by_for_connection: AwareDatetime | None = Field(default=None, description="Latest estimated boarding time for the displayed connection, allowing for the transfer walk and buffer.")
    stop_count: int | None = Field(default=None, ge=1)
    stop_ids: list[str] | None = Field(default=None, description="Ordered calls for this member of the line group.")


class DestinationCheck(BoardingLine):
    exit_stop_id: str
    towards: str
    example_departure: AwareDatetime


class HistoricalBoarding(BaseModel):
    source: Literal["gps_passage_history"]
    sample_days: int = Field(ge=0, description="Comparable historical days used to estimate this boarding.")
    eligible_days: int = Field(ge=1)
    scheduled_reference_departure: AwareDatetime = Field(description="Timetable reference for the representative service. Boarding uses the historical estimate.")
    ride_time_basis: Literal["representative_line_same_stops", "specific_line_in_historical_scenario"]


class JourneyEvidence(BaseModel):
    source: Literal["gps_passage_history", "timetable_fallback", "mixed_boarding_evidence"]
    status: Literal["insufficient_history"] | None = None
    witnessed_days: int = Field(ge=0)
    eligible_days: int = Field(ge=1)
    typical_arrival: AwareDatetime | None = None
    typical_wait_seconds: int | None = Field(default=None, ge=0, description="Median first-stop wait across complete historical scenarios. The itinerary follows a single day selected by finish time, so its displayed wait can differ.")
    cautious_wait_seconds: int | None = Field(default=None, ge=0, description="80th percentile of first-stop waits on days with a complete historical scenario.")
    arrival_spread_seconds: int | None = Field(default=None, ge=0, description="Seconds from the typical finish to the 80th percentile finish on those days.")
    cautious_arrival: AwareDatetime | None = Field(default=None, description="80th percentile of traced historical scenarios, when at least 80% of comparable days qualify. Walks and rides remain estimated.")


class PickupHistory(BaseModel):
    days: int = Field(ge=0, description="Dates with a past GPS sighting of a listed line at this platform in the window. Missing sightings do not establish cancellations or whether a bus served the exit.")
    eligible_days: int = Field(ge=1)
    window_seconds: int = Field(ge=1, description="Window after the estimated time the passenger reaches the first stop.")


class FirstBusForecast(BaseModel):
    at: AwareDatetime
    wait_seconds: int
    window_seconds: int
    days: int
    samples: int
    sighted_days: int
    sighted_checks: int
    connection_at_risk: bool | None = None


class PickupOutlook(BaseModel):
    days: int
    samples: int
    sighted_days: int
    sighted_checks: int
    observed_wait_s: int | None = Field(default=None, description="When the overall median is unknown, this describes only checks with a report within three hours on at least three dates. Never use it as a confirmed departure.")
    within_30_pct: int
    within_hour_pct: int
    median_wait_s: int | None
    median_at: AwareDatetime | None
    connection_at_risk: bool | None = Field(default=None, description="At the historical median pickup, the displayed ride and change would miss the next bus.")
    first_hour_wait_s: int = Field(description="Average wait for a listed line sighting, counting at most the first hour. Used to compare journeys. A missing sighting cannot prove a cancellation.")


class Bus(Leg):
    mode: Literal["bus"]
    pickup_history: PickupHistory | None = None
    first_bus_forecast: FirstBusForecast | None = Field(default=None, description="Typical first listed bus when GPS saw one within eight hours on at least three dates. Check coverage. Never substitute this into a connection without replanning.")
    pickup_outlook: PickupOutlook | None = Field(default=None, description="Historical first sighting near this stop, including days with missed connections. A line number may cover several destinations. The dated itinerary has its own departure time.")
    route_id: str
    route: str = Field(description="Route label shown to the rider.")
    agency: str
    trip_id: str
    boarding_routes: list[BoardingLine] | None = Field(default=None, description="Lines eligible for first-available boarding at the indicated platform and exit.")
    confirm_exit_stop: bool | None = Field(default=None, description="Some runs of the displayed line miss the exit. Confirm the stop before boarding.")
    check_destination_routes: list[DestinationCheck] | None = Field(default=None, description="Other lines to take only after confirming the exit. Excluded from the ordinary boarding group and its wait prediction.")
    boarding_estimate: HistoricalBoarding | None = None
    boarding_position: BoardingPosition | None = Field(default=None, description="Upstream position used to predict boarding time for this trip.")
    origin_departure: OriginDeparture | None = Field(default=None, description="Dated GPS evidence at the first public stop. A downstream sighting alone cannot confirm the departure there. Absence of a matched report leaves the start unconfirmed.")
    live_run_id: str | None = Field(default=None, description="Opaque vehicle-run identifier when multiple corroborated vehicles share this scheduled trip.")
    geometry_source: Literal["gtfs_shape", "ordered_stops"]
    model_sources: dict[str, int] = Field(description="Count of route intervals by timing source.")
    stop_count: int = Field(description="Served stops after boarding through alighting, inclusive.")
    stops: list[Place]
    skipped_stops: list[Place]
    calls: list[StopCall]
    same_platform_services: list[PlatformService] = Field(default_factory=list, description="Other direct lines serving the same boarding and alighting platforms. One eligible departure per line within 30 minutes of the passenger’s ready time.")


class PlatformComparison(BaseModel):
    days: int = Field(ge=3, description="Earlier dates with usable passages for at least half the nearby departure times.")
    eligible_days: int = Field(ge=3)
    median_seconds: int = Field(ge=0, description="Typical total duration across those dates, including walks, waits and changes. Used for ranking only.")


class TransferRisk(BaseModel):
    """Readiness for the advertised change, using past pickups and estimated rides and walks."""
    change_number: int
    stop: str
    route: str
    departure: AwareDatetime
    eligible_days: int
    checked_days: int
    on_time_days: int
    probability: float | None = Field(ge=0, le=1, description=(
        "Share of checked dates on which the passenger could reach the platform by the time shown. "
        "Null when too few dates are available. This cannot confirm boarding."))
    recovery_days: int
    recovery_delay_seconds: int | None = Field(description=(
        "On late days with another sighting, average time from the advertised departure "
        "to the next eligible sighting after the passenger could reach the platform."))
    late_ready_at: AwareDatetime | None = Field(description=(
        "Example time to try a backup search, based on the median late arrival at this platform."))


class RiskComparison(BaseModel):
    days: int
    previous_late_days: int
    late_days: int
    median_delay_seconds: int = Field(description=(
        "Median delay in seconds for the recommended option on shared dates. "
        "Early simulated finishes contribute zero."))


class JourneySteps(BaseModel):
    transfer_risk: list[TransferRisk] | None = None
    risk_comparison: RiskComparison | None = None
    selection_note: str | None = Field(default=None, description="Why a more dependable pickup or connection moved this journey to first place.")
    departure: AwareDatetime = Field(description="Requested time to leave the origin.")
    arrival: AwareDatetime = Field(description="Estimated arrival at the destination after the final walk.")
    duration_seconds: int = Field(description="Sum of walk, wait and ride seconds.")
    transfers: int
    recommendation_reason: Literal["better_supported_pickup", "earlier_with_history", "shorter_historical_wait", "historical_journey_comparison", "more_frequent_sightings", "historical_pickup_risk"] | None = None
    platform_comparison: PlatformComparison | None = None
    reliability: JourneyEvidence | None = None
    walk_seconds: int
    access_walk_seconds: int = Field(description="Origin to first boarding platform. Zero when already there.")
    transfer_walk_seconds: int
    egress_walk_seconds: int = Field(description="Final alighting platform to destination.")
    wait_seconds: int
    ride_seconds: int
    legs: list[Annotated[Walk | Wait | Bus, Field(discriminator="mode")]]


class ConnectionUpdate(BaseModel):
    status: Literal["replanned", "backup", "no_replacement"]
    change_number: int
    delayed_stop: str
    typical_pickup: AwareDatetime
    board_by: AwareDatetime
    missed_stop: str
    missed_route: str
    missed_departure: AwareDatetime
    earlier_arrival: AwareDatetime
    sighted_checks: int
    samples: int
    changes_rechecked: int
    on_time_days: int
    eligible_days: int


class OriginalJourney(JourneySteps):
    boarding_options: list[JourneySteps] = Field(default_factory=list, description=(
        "Additional exits already included in this journey's forecast. At the final boarding platform, "
        "take the first eligible line across the main journey and these branches. Follow the exit and "
        "walk for that line. Each branch illustrates a complete historical scenario."))


class Itinerary(OriginalJourney):
    backup_journey: OriginalJourney | None = Field(default=None, description="Later alternative if a well-supported earlier pickup fails.")
    connection_update: ConnectionUpdate | None = Field(default=None, description="Past pickups suggest a missed change. A replanned journey uses reachable dated services. With no_replacement the arrival depends on making the original change.")
    earlier_journey: OriginalJourney | None = Field(default=None, description="Original, conditional journey if you catch the earlier bus. Excluded from the replacement arrival.")


class SearchLimits(BaseModel):
    max_transfers: int
    horizon_seconds: int
    max_walk_m: int
    transfer_walk_m: int
    transfer_buffer_seconds: int
    endpoint_stops_considered: int = Field(description="Number of reachable platforms at the end with more choices. Both ends include every platform within the mapped walking limit.")
    direct_endpoints: Literal["all_in_walking_radius"] | None = Field(default=None, description="Direct-service searches consider connecting stops throughout the walking radius.")
    max_transfer_candidates: int


class Comparison(BaseModel):
    departure: AwareDatetime
    fastest_seconds: int | None
    arrival: AwareDatetime | None
    warnings: list[str]


class ConditionalItinerary(Itinerary):
    boarding_status: Literal["only_if_bus_is_present"]
    shift_seconds: int = Field(gt=0, le=60)
    assumption: str


class BoardingAlert(BoardingEvidence):
    route_id: str
    route: str
    trip_id: str
    live_run_id: str | None = None
    platform: Place
    alighting_stop: Place
    predicted_departure: AwareDatetime
    ready_at: AwareDatetime = Field(description="Requested departure plus verified walking time to this platform.")
    seconds_before_ready: int = Field(gt=0, le=60)
    access_walk_seconds: int = Field(ge=0)
    source: Literal["live"]
    catchable: Literal[False]
    message: str
    conditional_itinerary: ConditionalItinerary | None = None
    fallback_itinerary: Itinerary | None = Field(default=None, description="Feasible option boarding later at the same platform, if the conditional service has left.")


class NearbyDirectDeparture(PlatformService):
    destination_at: AwareDatetime = Field(description="Estimated arrival including the final mapped walk, only if you can reach the boarding platform in time.")
    boarding_stop: Place
    alighting_stop: Place
    departure_at: AwareDatetime = Field(description="Departure at the named platform, conditional on the passenger already being there.")
    alight_at: AwareDatetime = Field(description="Estimated time at the alighting platform.")
    straight_line_to_board_m: int = Field(ge=0, description="Separation of the starting pin and platform. Walking distance and time to board are unknown.")
    egress_walk_seconds: int = Field(ge=0, description="Mapped walk from the alighting platform to the destination.")


class EarlierBoardingOption(PlatformService):
    boarding_stop: Place
    alighting_stop: Place
    service_date: date
    access_walk_seconds: int = Field(gt=0)
    access_walk_distance_m: int = Field(ge=0)
    walk_ready_at: AwareDatetime = Field(description="Requested departure plus the mapped walking time to this stop.")
    seconds_before_walk_ready: int = Field(gt=0,description="How much earlier the rider must arrive to meet this forecast.")
    egress_walk_seconds: int = Field(ge=0)


class EstimatedStreetWalk(BaseModel):
    distance_m: int = Field(ge=0)
    seconds: int = Field(ge=0)
    geometry: list[tuple[float, float]]
    source: str
    warning: str


class NearbyAlightingOption(BaseModel):
    final_walk_budget_seconds: int | None = Field(default=None, gt=0, description="Time from the estimated bus exit to the earliest displayed complete arrival. The actual walking route is unknown.")
    journey: Itinerary = Field(description="From the requested origin through the last bus stop only.")
    alighting_stop: Place
    destination: Place
    straight_line_distance_m: int = Field(ge=0, description="Point-to-point separation, not walking distance.")
    estimated_walk: EstimatedStreetWalk | None = Field(default=None, description="Independently mapped street route when available; pedestrian access is uncertain.")


class BalancedChoices(BaseModel):
    primary_count: int = Field(ge=0, le=3, description="Number of immediately visible choices. Three are shown whenever the response contains at least three distinct feasible journeys. Up to two more follow.")
    faster_index: int | None = Field(default=None, description="Index in journeys of the faster option in the walking comparison.")
    less_walking_index: int | None = Field(default=None, description="Index in journeys of the shorter-walk option used for the time and walking comparison.")
    time_saved_seconds: int | None = None
    extra_walk_seconds: int | None = None


class AlternativeExit(BaseModel):
    board_by_to_match_arrival: dict[str, AwareDatetime] = Field(description="Latest boarding time per extra route to match the recommended finish, including the final walk. This is a comparison, not a predicted departure.")
    additional_route_ids: list[str] = Field(description="Extra eligible lines at the first journey's boarding platform. Match these IDs to boarding_routes for line-specific ride times.")
    journey: Itinerary = Field(description="Directions via the other exit. The forecast covers its full group of eligible lines.")


class NearbyStopService(BaseModel):
    ready_at: AwareDatetime = Field(description="Illustrative time to be at the platform, 15 minutes after departure or 20 in the wider search. Access is unverified.")
    origin_gap_m: int = Field(ge=0, description="Straight-line distance to boarding. No walking route implied.")
    destination_gap_m: int = Field(ge=0, description="Straight-line distance from last stop to destination.")
    legs: list[Annotated[Walk | Wait | Bus, Field(discriminator="mode")]]


class JourneyResult(BaseModel):
    nearby_stop_service: NearbyStopService | None = Field(default=None, description="Illustrative service between nearby platforms. Both outside walks are excluded. No destination arrival is claimed.")
    origin: Place
    replay: ReplayInfo | None = None
    destination: Place
    departure: AwareDatetime
    issued_asof: AwareDatetime = Field(description="Cutoff for receiving observations used in this forecast or replay.")
    journeys: list[Itinerary] = Field(description="Ranked alternatives. Empty if no usable path was found within the search limits.")
    balanced_choices: BalancedChoices | None = None
    other_exits: list[AlternativeExit] = Field(default_factory=list, description="Up to two other mapped exits for the recommended direct journey, using additional lines from the same platform.")
    walking_alternative: WalkingAlternative | None = None
    nearby_alighting_option: NearbyAlightingOption | None = Field(default=None, description="A ride ending near the destination with an uncertain final walk. Its arrival time refers to the bus stop.")
    direct_from_nearby_platforms: list[NearbyDirectDeparture] = Field(default_factory=list, description="Direct services from nearby platforms when the walk to board cannot be verified within the search limit. Times start at the boarding platform. These services are separate from the ranked door-to-door journeys.")
    other_starting_stops: list[OtherStartingStop] = Field(default_factory=list, description="Nearby stops without mapped directions. When possible Atlas already includes the estimated walk in the search and gives the time you might reach the stop.")
    boarding_alerts: list[BoardingAlert] = Field(default_factory=list, description="Direct services whose fresh live estimate just precedes the rider’s platform arrival. These are excluded from feasible itineraries.")
    earlier_boarding_options: list[EarlierBoardingOption] = Field(default_factory=list, description="Upcoming direct departures before the mapped walk to board can finish. One upcoming departure per platform and line. Board only if you can reach that exact stop by its predicted departure; the planner does not time an alternative first mile.")
    warnings: list[str]
    limits: SearchLimits
    source: str
    comparison: Comparison | None = None
