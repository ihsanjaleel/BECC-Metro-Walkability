"""Pure-Python rules for turning OpenStreetMap data into a pedestrian network (no arcpy here).

Link status (field 'status'):
    Public       usable by anyone on foot, no known restriction          -> in every network
    Conditional  known restriction: ticket, opening hours, customers,
                 station premises, permissive access                      -> 'conditional' network only
    Uncertain    access not verifiable from OSM (unnamed service roads,
                 links inside likely gated premises, private gates)      -> 'all' network only; verify
    Excluded     not legally or physically walkable                       -> never in a network
Every non-Public link carries a 'reason' so that it can be checked and its status overridden.
"""

MAIN = {"trunk": "Arterial", "trunk_link": "Arterial", "primary": "Arterial", "primary_link": "Arterial",
        "secondary": "Sub-arterial", "secondary_link": "Sub-arterial",
        "tertiary": "Collector", "tertiary_link": "Collector"}
LOCAL = {"residential": "Local", "unclassified": "Local", "living_street": "Local", "service": "Service road",
         "road": "Local", "track": "Track"}
PATHS = {"pedestrian": "Pedestrian street", "footway": "Footway", "path": "Path", "steps": "Steps",
         "cycleway": "Cycleway", "corridor": "Indoor corridor", "bridleway": "Path"}
DROP_HIGHWAY = {"proposed", "construction", "abandoned", "disused", "platform", "raceway", "bus_guideway",
                "services", "rest_area", "elevator", "escape", "busway", "emergency_bay", "razed"}
# access=permissive is public in practice (the owner allows passage), so it is no longer conditional (7 Dec 2026)
CONDITIONAL_ACCESS = {"destination", "customers", "delivery", "permit", "private;customers"}
NO_ACCESS = {"private", "no"}
NAMED_STREET_CHECK = {"primary", "primary_link", "secondary", "secondary_link", "tertiary", "tertiary_link",
                      "unclassified", "residential", "living_street"}
FOOT_OK = {"yes", "designated", "permissive", "official"}

import re
OPEN_NEIGHBOURHOOD = re.compile(r"\b(layout|nagar|nagara|colony|stage|block|extension|halli|palya|pura|puram|village|sector|town)\b", re.I)
GATED_INSTITUTION = re.compile(r"\b(drdo|isro|hal|bel|army|air force|navy|defence|crpf|bsf|police|railway|quarters)\b", re.I)


def road_class(highway):
    return MAIN.get(highway) or LOCAL.get(highway) or PATHS.get(highway)


def classify_tags(t):
    """Status from tags alone. Returns None for ways that are not walk links at all.
    Returns (status, reason, road_class, flags). flags: set of names checked later with geometry."""
    hw = t.get("highway", "")
    if not hw or hw in DROP_HIGHWAY or t.get("area") == "yes":
        return None
    if hw in ("motorway", "motorway_link"):
        return "Excluded", "Motorway", "Motorway", set()
    rc = road_class(hw)
    if rc is None:
        return None
    # separately drawn sidewalks are kept: station stairs, crossings and footpaths often join the sidewalk, not the
    # road centreline, so dropping them cuts those links off. Own class so street-km totals can leave them out.
    if hw == "footway" and t.get("footway") == "sidewalk":
        rc = "Sidewalk"
    # road-centreline method (7 Dec 2026): separately drawn sidewalks and the crossings between them are left out;
    # the road centreline stands in for the footpath. Step 3 joins any stair, bridge or path left hanging to the road.
    if hw in ("footway", "path", "cycleway") and t.get("footway") in ("sidewalk", "crossing"):
        return "Excluded", f"Separately drawn {t['footway']}: the road centreline is used instead", rc, set()
    foot, access, service = t.get("foot", ""), t.get("access", ""), t.get("service", "")
    flags = set()
    if foot == "no":
        return "Excluded", "foot=no", rc, flags
    if access in NO_ACCESS and foot not in FOOT_OK:
        # a named street of a public road class tagged private may be a gated layout or a tagging error:
        # keep it out of the public network but list it for checking
        if t.get("name") and hw in NAMED_STREET_CHECK:
            return "Uncertain", f"access={access} on a named street (gated layout or tagging error? verify)", rc, flags
        return "Excluded", f"access={access}", rc, flags
    if service in ("driveway", "parking_aisle", "drive-through"):
        return "Excluded", f"service={service} (private driveway / parking)", rc, flags

    is_bridge = t.get("bridge", "no") not in ("no", "")
    is_tunnel = t.get("tunnel", "no") not in ("no", "", "culvert", "building_passage")   # passages are walkable
    layer = _int(t.get("layer", "0"))
    name = t.get("name", "")
    sidewalk = t.get("sidewalk", "") in ("both", "left", "right", "yes", "separate")
    if hw in MAIN or hw in LOCAL:
        # only an explicit bridge / tunnel tag (or "underpass" in the name) marks a grade-separated road; a layer tag
        # alone does not: mappers put layer=1 / -1 on ordinary streets beside or under viaducts and drains
        # (e.g. Netharavathi Road, Gangappa Layout, wrongly cut off in the 2 Dec run)
        if is_bridge and foot not in FOOT_OK and not sidewalk:
            flags.add("road_bridge")          # decided with length in step 3
        if (is_tunnel or "underpass" in name.lower()) and foot not in FOOT_OK and not sidewalk:
            flags.add("road_underpass")
        if any(k in name.lower() for k in ("flyover", "elevated", "expressway", "skyway")):
            flags.add("named_flyover")
    if hw in PATHS and (is_bridge or layer >= 1 or hw == "steps"):
        flags.add("path_bridge")              # railway FOB test in step 3

    foot_yes = foot in ("yes", "designated", "official")
    if foot in CONDITIONAL_ACCESS:
        return "Conditional", f"foot={foot}", rc, flags
    if access in CONDITIONAL_ACCESS and not foot_yes:
        return "Conditional", f"access={access}", rc, flags
    if hw in PATHS and t.get("opening_hours"):
        return "Conditional", f"opening hours {t['opening_hours']}", rc, flags
    if hw == "corridor" or t.get("indoor") == "yes":
        return "Conditional", "inside a building or station (opening hours / paid area to verify)", rc, flags
    # tracks, highway=road, unnamed service roads and informal paths with no access restriction are public
    # (7 Dec 2026): they are left out only for being unconfirmed. Those inside gated premises are still caught by
    # the land-area rule in step 3; driveways and parking aisles are excluded above.
    return "Public", "", rc, flags


def _int(v):
    try:
        return int(float(str(v).split(";")[0]))
    except ValueError:
        return 0


def split_points(ways_nodes):
    """Nodes where links must be split: shared by two or more ways, plus every way end."""
    count = {}
    for nodes in ways_nodes:
        for n in set(nodes):
            count[n] = count.get(n, 0) + 1
        count[nodes[0]] = count.get(nodes[0], 0) + 2
        count[nodes[-1]] = count.get(nodes[-1], 0) + 2
    return {n for n, c in count.items() if c >= 2}


def split_way(nodes, splits):
    """Split a node list at split nodes -> list of node lists (each with >= 2 nodes)."""
    parts, cur = [], [nodes[0]]
    for n in nodes[1:]:
        cur.append(n)
        if n in splits:
            if len(cur) >= 2:
                parts.append(cur)
            cur = [n]
    if len(cur) >= 2:
        parts.append(cur)
    return parts


def area_kind(t):
    """(hardness, kind) for a land / premises polygon, or None.
    'restricted'  -> links inside are Excluded (unless they are main roads)
    'gated'       -> links inside are Uncertain (likely gated; verify)
    'station'     -> paths inside are Conditional (station premises)"""
    lu, am = t.get("landuse", ""), t.get("amenity", "")
    named = bool(t.get("name"))
    if t.get("military") or lu == "military":
        return "restricted", "Defence land"
    if t.get("aeroway") == "aerodrome":
        return "restricted", "Airfield"
    if lu == "railway":
        return "restricted", "Railway / metro land (yard, depot)"
    if am == "prison":
        return "restricted", "Prison"
    if lu == "construction":
        return "restricted", "Construction site"
    if t.get("access") in NO_ACCESS:
        return "restricted", "Area tagged access=private/no"
    if t.get("railway") == "station" or t.get("public_transport") == "station":
        return "station", "Station premises"
    if am in ("school", "college", "university", "hospital", "police", "fire_station", "kindergarten") or lu == "institutional":
        return "gated", f"Campus ({am or lu})"
    if lu in ("industrial", "commercial", "retail") and named:
        return "gated", f"Named {lu} premises (tech park, factory, mall?)"
    if lu == "residential" and named:
        # a named layout, nagar, colony or stage is an open neighbourhood (e.g. Pai Layout), not a gated complex
        nm = t.get("name", "")
        if OPEN_NEIGHBOURHOOD.search(nm) and not GATED_INSTITUTION.search(nm):
            return None
        return "gated", "Named residential complex"
    return None


def rings_from_relation(members):
    """Chain the outer member ways of a multipolygon into closed rings of (lon, lat)."""
    segs = [[(p["lon"], p["lat"]) for p in m.get("geometry", [])] for m in members
            if m.get("type") == "way" and m.get("role", "outer") in ("outer", "") and m.get("geometry")]
    rings = []
    while segs:
        ring = segs.pop(0)
        changed = True
        while ring[0] != ring[-1] and changed:
            changed = False
            for i, s in enumerate(segs):
                if s[0] == ring[-1]:
                    ring += s[1:]
                elif s[-1] == ring[-1]:
                    ring += s[::-1][1:]
                elif s[-1] == ring[0]:
                    ring = s[:-1] + ring
                elif s[0] == ring[0]:
                    ring = s[::-1][:-1] + ring
                else:
                    continue
                segs.pop(i)
                changed = True
                break
        if ring[0] == ring[-1] and len(ring) >= 4:
            rings.append(ring)
    return rings
