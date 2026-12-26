"""Sample the *content* of a synthetic GST invoice (no layout here).

Everything is internally consistent: valid GSTIN check characters, PAN initials matching the
business name, CGST = SGST for intra-state supply and IGST for inter-state, totals that add up,
amount in words matching the grand total. That consistency is what the rule checks exploit later,
and the exact values are the ground truth for evaluation.

All names and identifiers are random and fictional. No real person's or business's data.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from ..gst import (STATE_CODES, amount_in_words, make_gstin, make_pan, name_initial, r2)

# ------------------------------------------------------------------ catalogue
# (description, HSN/SAC, unit, (min price, max price), GST rate %). Rates are illustrative.
CATALOGUE: dict[str, list[tuple]] = {
    "grocery": [
        ("Basmati Rice (25 kg bag)", "1006", "Bag", (1400, 2600), 5),
        ("Toor Dal (branded, 1 kg)", "0713", "Kg", (110, 180), 5),
        ("Refined Sunflower Oil (15 L tin)", "1512", "Tin", (1800, 2600), 5),
        ("Sugar (50 kg bag)", "1701", "Bag", (1900, 2400), 5),
        ("Ghee (1 L pouch)", "0405", "Pcs", (550, 700), 5),
        ("Fresh Vegetables (assorted)", "0709", "Kg", (30, 80), 0),
        ("Aerated Soft Drink (2 L)", "2202", "Btl", (80, 110), 40),
    ],
    "stationery": [
        ("A4 Copier Paper 75 GSM (500 sheets)", "4802", "Ream", (240, 380), 18),
        ("Ball Pen (box of 50)", "9608", "Box", (150, 400), 18),
        ("Printer Toner Cartridge", "8443", "Pcs", (1800, 4500), 18),
        ("Office Chair (ergonomic)", "9401", "Pcs", (4500, 12000), 18),
        ("Box File (pack of 10)", "4820", "Pack", (300, 650), 18),
    ],
    "electrical": [
        ("LED Bulb 9W", "8539", "Pcs", (60, 140), 18),
        ("LED Tube Light 20W", "8539", "Pcs", (180, 350), 18),
        ("Ceiling Fan 1200 mm", "8414", "Pcs", (1500, 3200), 18),
        ("Copper Wire 1.5 sq mm (90 m coil)", "8544", "Coil", (1100, 1900), 18),
        ("MCB 32A Double Pole", "8536", "Pcs", (350, 800), 18),
    ],
    "electronics": [
        ('Laptop 14" i5 16GB/512GB', "8471", "Pcs", (42000, 68000), 18),
        ("Wireless Mouse", "8471", "Pcs", (350, 900), 18),
        ("Smartphone 128GB", "8517", "Pcs", (9000, 24000), 18),
        ("24-inch LED Monitor", "8528", "Pcs", (7500, 13000), 18),
        ("USB-C Charger 65W", "8504", "Pcs", (900, 2200), 18),
    ],
    "construction": [
        ("Portland Cement OPC 53 (50 kg)", "2523", "Bag", (330, 420), 18),
        ("TMT Steel Bar Fe500 12 mm", "7214", "Kg", (55, 72), 18),
        ("PVC Pipe 4 inch (6 m)", "3917", "Pcs", (450, 900), 18),
        ("River Sand", "2505", "CFT", (45, 75), 5),
        ("Red Clay Bricks", "6901", "Nos", (7, 12), 5),
    ],
    "textiles": [
        ("Cotton T-Shirt", "6109", "Pcs", (220, 480), 5),
        ("Cotton Saree", "5208", "Pcs", (900, 2400), 5),
        ("Men's Formal Shoes", "6403", "Pair", (1200, 2400), 5),
        ("Polyester Bedsheet (double)", "6302", "Pcs", (450, 1100), 5),
    ],
    "pharma": [
        ("Paracetamol 500 mg (strip of 10)", "3004", "Strip", (18, 35), 5),
        ("Hand Sanitiser 500 ml", "3808", "Btl", (120, 250), 18),
        ("Surgical Gloves (box of 100)", "4015", "Box", (350, 700), 5),
        ("Digital Thermometer", "9025", "Pcs", (180, 450), 5),
    ],
    "jewellery": [
        ("Gold Ring 22K", "7113", "Pcs", (25000, 60000), 3),
        ("Silver Anklet (pair)", "7113", "Pair", (1800, 5500), 3),
        ("Making Charges", "998892", "Lot", (1500, 6000), 5),
    ],
    "it_services": [
        ("IT Consulting Services", "998313", "Hrs", (1200, 3500), 18),
        ("Website Maintenance (monthly)", "998319", "Month", (5000, 25000), 18),
        ("Cloud Hosting Charges", "998315", "Month", (3000, 18000), 18),
    ],
    "logistics": [
        ("Goods Transport (GTA) Freight", "996511", "Trip", (4000, 18000), 5),
        ("Loading and Unloading Charges", "996719", "Lot", (800, 3500), 18),
        ("Warehousing Charges", "996729", "Month", (6000, 30000), 18),
    ],
    "facility": [
        ("Housekeeping Services", "998533", "Month", (15000, 60000), 18),
        ("Annual Maintenance Contract - AC", "998719", "Unit", (2500, 6000), 18),
        ("Security Services", "998525", "Month", (20000, 80000), 18),
    ],
}

TRADE_WORDS = {
    "grocery": ["Traders", "Provision Stores", "Wholesale Mart", "Agencies"],
    "stationery": ["Stationers", "Office Supplies", "Paper Mart"],
    "electrical": ["Electricals", "Electric Co", "Lighting House"],
    "electronics": ["Infotech", "Computers", "Digital Solutions", "Electronics"],
    "construction": ["Hardware", "Steel & Cement", "Building Materials", "Steels"],
    "textiles": ["Textiles", "Garments", "Fashions", "Handlooms"],
    "pharma": ["Pharma", "Medical Agencies", "Healthcare", "Surgicals"],
    "jewellery": ["Jewellers", "Gold Palace", "Ornaments"],
    "it_services": ["Technologies", "Softech", "IT Services", "Systems"],
    "logistics": ["Logistics", "Roadways", "Transport Co", "Carriers"],
    "facility": ["Facility Services", "Facility Management", "Services"],
}
NAME_STEMS = [
    "Shree Ganesh", "Sai Krishna", "Bharat", "Om Sai", "Laxmi", "Navkar", "Annapurna", "Kaveri",
    "Sahyadri", "Ganga", "Himalaya", "Sri Venkateswara", "Mahalaxmi", "Vardhaman", "Patel",
    "Sharma", "Reddy", "Iyer", "Gupta", "Mehta", "Kumar", "Vijay", "Surya", "Nandi", "Deccan",
    "Konkan", "Malabar", "Narmada", "Coromandel", "Rajdhani", "Jai Hind", "Tirupati", "Ambika",
    "Kalpataru", "Arihant", "Balaji", "Chamunda", "Dhanlaxmi", "Everest", "Fortune", "Golden",
    "Hari Om", "Indus", "Janata", "Kesari", "Lotus", "Matrix", "Nilgiri", "Orchid", "Pragati",
    "Quality", "Royal", "Siddhi", "Trimurti", "Utkal", "Vasant", "Yamuna", "Zenith",
]
ENTITY_SUFFIX = {"C": ["Pvt Ltd", "Private Limited", "Limited"], "F": ["LLP", "& Co.", "& Sons"], "P": [""]}

CITIES = {
    "27": (["Mumbai", "Pune", "Nagpur", "Nashik", "Thane"], "4"),
    "29": (["Bengaluru", "Mysuru", "Hubballi", "Mangaluru"], "5"),
    "07": (["New Delhi", "Delhi"], "11"),
    "33": (["Chennai", "Coimbatore", "Madurai"], "6"),
    "36": (["Hyderabad", "Warangal"], "5"),
    "24": (["Ahmedabad", "Surat", "Vadodara", "Rajkot"], "3"),
    "09": (["Lucknow", "Noida", "Kanpur", "Varanasi"], "2"),
    "19": (["Kolkata", "Howrah", "Siliguri"], "7"),
    "32": (["Kochi", "Thiruvananthapuram", "Kozhikode"], "6"),
    "08": (["Jaipur", "Udaipur", "Jodhpur"], "3"),
    "23": (["Indore", "Bhopal", "Gwalior"], "4"),
    "06": (["Gurugram", "Faridabad", "Panipat"], "1"),
    "37": (["Visakhapatnam", "Vijayawada", "Guntur"], "5"),
    "21": (["Bhubaneswar", "Cuttack"], "7"),
    "03": (["Ludhiana", "Amritsar", "Jalandhar"], "1"),
    "10": (["Patna", "Gaya"], "8"),
    "30": (["Panaji", "Margao"], "4"),
    "18": (["Guwahati"], "7"),
}
STREETS = ["MG Road", "Station Road", "Industrial Estate, Phase II", "Gandhi Nagar", "Market Yard",
           "Nehru Chowk", "Ring Road", "Sector 18", "Old Bazaar", "Link Road", "Main Road, Ward 7",
           "Transport Nagar", "Civil Lines", "Gandhi Road", "Kalyan Nagar", "Laxmi Road",
           "Netaji Subhash Marg", "Rajaji Street", "Sardar Patel Road", "Temple Street"]
PREMISES = ["Shop No. {n}", "Plot No. {n}", "Unit {n}B", "{n}/A", "Door No. {n}", "Gala No. {n}",
            "Office {n}, 2nd Floor", "No. {n}"]


@dataclass
class Party:
    name: str
    entity: str
    pan: str
    gstin: str
    address: str
    city: str
    state_code: str
    pin: str

    @property
    def state(self) -> str:
        return STATE_CODES[self.state_code]


@dataclass
class LineItem:
    description: str
    hsn: str
    quantity: Decimal
    unit: str
    unit_price: Decimal
    gst_rate: Decimal
    taxable_value: Decimal = Decimal(0)
    cgst: Decimal = Decimal(0)
    sgst: Decimal = Decimal(0)
    igst: Decimal = Decimal(0)


@dataclass
class Invoice:
    id: str
    invoice_number: str
    invoice_date: date
    seller: Party
    buyer: Party
    place_of_supply_code: str
    items: list[LineItem]
    intra_state: bool
    taxable_value: Decimal = Decimal(0)
    cgst: Decimal = Decimal(0)
    sgst: Decimal = Decimal(0)
    igst: Decimal = Decimal(0)
    round_off: Decimal = Decimal(0)
    grand_total: Decimal = Decimal(0)
    amount_in_words: str = ""
    extra: dict = field(default_factory=dict)

    def ground_truth(self) -> dict:
        """The answers a perfect reader should return. Money as numbers rounded to paise."""
        f = float
        return {
            "invoice_number": self.invoice_number,
            "invoice_date": self.invoice_date.isoformat(),
            "seller_name": self.seller.name,
            "seller_gstin": self.seller.gstin,
            "buyer_name": self.buyer.name,
            "buyer_gstin": self.buyer.gstin,
            "place_of_supply": STATE_CODES[self.place_of_supply_code],
            "taxable_value": f(self.taxable_value),
            "cgst": f(self.cgst),
            "sgst": f(self.sgst),
            "igst": f(self.igst),
            "round_off": f(self.round_off),
            "grand_total": f(self.grand_total),
            "amount_in_words": self.amount_in_words,
            "line_items": [
                {"description": it.description, "hsn": it.hsn, "quantity": f(it.quantity),
                 "unit": it.unit, "unit_price": f(it.unit_price), "gst_rate": f(it.gst_rate),
                 "taxable_value": f(it.taxable_value)}
                for it in self.items
            ],
        }


def _party(rng: random.Random, trade: str, state_code: str) -> Party:
    entity = rng.choices(["C", "F", "P"], weights=[4, 3, 3])[0]
    stem = rng.choice(NAME_STEMS)
    name = f"{stem} {rng.choice(TRADE_WORDS[trade])}"
    suffix = rng.choice(ENTITY_SUFFIX[entity])
    if suffix:
        name = f"{name} {suffix}"
    # A proprietor's PAN carries the owner's surname initial, not the shop's; firms/companies carry the name's.
    initial = name_initial(name) if entity in "CF" else rng.choice("ABCDEGJKMNPRSTV")
    pan = make_pan(rng, entity, initial)
    cities, pin_prefix = CITIES[state_code]
    pin = pin_prefix + "".join(str(rng.randint(0, 9)) for _ in range(6 - len(pin_prefix)))
    premise = rng.choice(PREMISES).format(n=rng.randint(1, 240))
    return Party(name=name, entity=entity, pan=pan, gstin=make_gstin(rng, state_code, pan),
                 address=f"{premise}, {rng.choice(STREETS)}", city=rng.choice(cities),
                 state_code=state_code, pin=pin)


def _invoice_number(rng: random.Random, d: date, seller: Party) -> str:
    fy_start = d.year if d.month >= 4 else d.year - 1
    fy_long, fy_short = f"{fy_start}-{(fy_start + 1) % 100:02d}", f"{fy_start % 100:02d}-{(fy_start + 1) % 100:02d}"
    initials = "".join(w[0] for w in seller.name.split()[:3]).upper()
    n = rng.randint(1, 4999)
    return rng.choice([
        f"INV/{fy_long}/{n:04d}", f"{initials}/{fy_short}/{n}", f"GST-{n + 1000}",
        f"TI-{n:06d}", f"{initials}-{n:05d}", f"{fy_short}/{initials}/{n:03d}", f"B{n}",
    ])


def _quantity(rng: random.Random, unit: str, price: float) -> Decimal:
    if unit in {"Kg", "CFT"}:
        v = rng.choice([rng.randint(5, 500), round(rng.uniform(2, 120), 1)])
        return Decimal(int(v)) if float(v).is_integer() else Decimal(str(v))
    if unit == "Hrs":
        return Decimal(rng.choice([4, 8, 10, 16, 20, 24, 40, 60]))
    if price > 20000:
        return Decimal(rng.randint(1, 6))
    if price > 2000:
        return Decimal(rng.randint(1, 20))
    return Decimal(rng.choice([rng.randint(1, 50), rng.randint(50, 500)]))


def sample_invoice(rng: random.Random, idx: int) -> Invoice:
    trade = rng.choice(list(CATALOGUE))
    seller_state = rng.choice(list(CITIES))
    intra = rng.random() < 0.55
    buyer_state = seller_state if intra else rng.choice([s for s in CITIES if s != seller_state])
    seller = _party(rng, trade, seller_state)
    buyer = _party(rng, rng.choice(list(CATALOGUE)), buyer_state)

    d = date(2025, 10, 1) + timedelta(days=rng.randint(0, 440))
    items_pool = CATALOGUE[trade]
    n_items = rng.choices([1, 2, 3, 4, 5, 6, 8], weights=[2, 4, 5, 4, 3, 2, 1])[0]
    items: list[LineItem] = []
    for _ in range(n_items):
        desc, hsn, unit, (lo, hi), rate = rng.choice(items_pool)
        price = r2(rng.uniform(lo, hi) if hi < 1000 else round(rng.uniform(lo, hi), -1))
        qty = _quantity(rng, unit, float(price))
        taxable = r2(qty * price)
        it = LineItem(desc, hsn, qty, unit, price, Decimal(rate), taxable)
        if intra:
            it.cgst = it.sgst = r2(taxable * Decimal(rate) / 200)
        else:
            it.igst = r2(taxable * Decimal(rate) / 100)
        items.append(it)

    inv = Invoice(id=f"inv_{idx:04d}", invoice_number=_invoice_number(rng, d, seller), invoice_date=d,
                  seller=seller, buyer=buyer, place_of_supply_code=buyer_state, items=items,
                  intra_state=intra)
    inv.taxable_value = sum((i.taxable_value for i in items), Decimal(0))
    inv.cgst = sum((i.cgst for i in items), Decimal(0))
    inv.sgst = sum((i.sgst for i in items), Decimal(0))
    inv.igst = sum((i.igst for i in items), Decimal(0))
    exact = inv.taxable_value + inv.cgst + inv.sgst + inv.igst
    use_round_off = rng.random() < 0.7
    inv.grand_total = exact.quantize(Decimal("1"), rounding=ROUND_HALF_UP) if use_round_off else exact
    inv.round_off = r2(inv.grand_total - exact)
    inv.grand_total = r2(inv.grand_total)
    inv.amount_in_words = amount_in_words(inv.grand_total)
    inv.extra["trade"] = trade
    return inv
