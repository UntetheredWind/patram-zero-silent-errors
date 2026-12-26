"""Party names with the address running on ("Sharma Traders, Pune").

Not tied to a layout: it looks only at the name itself and at the buyer's or seller's GSTIN. A comma followed by
something other than a legal ending is suspicious in any business name. If what follows is a known place, in the state
that party's GSTIN names, it is an address and the name is cut there; otherwise the name is only flagged. Names that
really contain a comma ("Khanna, Mehta and Co") are flagged too, which costs a review, not an error.
"""
from __future__ import annotations

import re

from .gst import STATE_CODES

_LEGAL = re.compile(r"(?i)^\W*(pvt|private|ltd|limited|llp|inc|co|company|corporation|corp|huf|opc|& ?co|and co|regd?)\b[\w\s.()&]*$")

# Larger Indian cities by GST state code, written from general knowledge and not from the generator's city list.
_CITIES = {
    "01": "srinagar jammu anantnag baramulla udhampur", "02": "shimla solan mandi dharamshala baddi kullu manali",
    "03": "ludhiana amritsar jalandhar patiala bathinda mohali hoshiarpur pathankot moga batala phagwara khanna",
    "04": "chandigarh", "05": "dehradun haridwar roorkee haldwani rudrapur kashipur rishikesh nainital",
    "06": "faridabad gurugram gurgaon panipat ambala yamunanagar rohtak hisar karnal sonipat panchkula bhiwani sirsa rewari kurukshetra",
    "07": "delhi|new delhi",
    "08": "jaipur jodhpur kota bikaner ajmer udaipur bhilwara alwar bharatpur sikar pali|sri ganganagar",
    "09": "lucknow kanpur ghaziabad agra varanasi meerut prayagraj allahabad bareilly aligarh moradabad saharanpur gorakhpur noida firozabad jhansi muzaffarnagar mathura ayodhya rampur|greater noida",
    "10": "patna gaya bhagalpur muzaffarpur darbhanga purnia arrah begusarai katihar chapra", "11": "gangtok namchi",
    "12": "itanagar naharlagun", "13": "kohima dimapur", "14": "imphal", "15": "aizawl", "16": "agartala", "17": "shillong tura",
    "18": "guwahati silchar dibrugarh jorhat nagaon tinsukia tezpur",
    "19": "kolkata howrah durgapur asansol siliguri bardhaman malda kharagpur haldia kalyani barasat",
    "20": "ranchi jamshedpur dhanbad bokaro hazaribagh deoghar giridih",
    "21": "bhubaneswar cuttack rourkela berhampur sambalpur puri balasore",
    "22": "raipur bhilai bilaspur korba durg rajnandgaon raigarh jagdalpur",
    "23": "indore bhopal jabalpur gwalior ujjain sagar dewas satna ratlam rewa",
    "24": "ahmedabad surat vadodara rajkot bhavnagar jamnagar gandhinagar junagadh anand morbi vapi bharuch navsari ankleshwar",
    "26": "daman diu silvassa",
    "27": "mumbai pune nagpur thane nashik aurangabad solapur kolhapur amravati nanded sangli jalgaon akola latur dhule ahmednagar satara bhiwandi|navi mumbai|pimpri chinchwad",
    "29": "bengaluru bangalore mysuru mysore hubballi hubli mangaluru mangalore belagavi belgaum davanagere ballari shivamogga tumakuru udupi kalaburagi",
    "30": "panaji margao mapusa ponda|vasco da gama",
    "32": "kochi cochin ernakulam thiruvananthapuram kozhikode calicut thrissur kollam palakkad alappuzha kottayam kannur malappuram",
    "33": "chennai coimbatore madurai tiruchirappalli trichy salem tirunelveli tiruppur erode vellore thoothukudi hosur sivakasi karur",
    "34": "puducherry pondicherry karaikal", "35": "port blair", "31": "kavaratti",
    "36": "hyderabad warangal nizamabad karimnagar khammam secunderabad", "38": "leh kargil",
    "37": "visakhapatnam vijayawada guntur nellore kurnool tirupati rajahmundry kakinada anantapur kadapa eluru",
}
PLACES: dict[str, set[str]] = {}
for _code, _names in _CITIES.items():
    _single, *_multi = _names.split("|")
    for _n in ([_names] if _code == "35" else _single.split() + _multi):
        PLACES.setdefault(_n, set()).add(_code)
PLACES["delhi"].add("07")
for _code, _state in STATE_CODES.items():
    PLACES.setdefault(_state.lower(), set()).add(_code)


def check_name(name, gstin=None) -> dict | None:
    """{"status": ok | repaired | suspect, "value", "why"}; None if the field is blank."""
    if not name:
        return None
    name = str(name).strip()
    head, comma, tail = name.partition(",")
    if not comma or _LEGAL.match(tail):
        return {"status": "ok", "value": name, "why": ""}
    parts = [re.sub(r"[\d\-.()]+", " ", p).strip().lower() for p in tail.split(",")]
    states = [PLACES.get(re.sub(r"\s+", " ", p)) for p in parts if p]
    code = re.sub(r"\s", "", str(gstin or ""))[:2]
    if len(head.split()) >= 2 and states and all(states):
        if all(code in s for s in states):
            return {"status": "repaired", "value": head.strip(), "why": f"'{tail.strip()}' is a place in the state of this party's GSTIN"}
        return {"status": "suspect", "value": name, "why": f"'{tail.strip()}' is a place name"}
    return {"status": "suspect", "value": name, "why": f"text after a comma: '{tail.strip()}'"}
