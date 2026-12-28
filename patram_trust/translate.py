"""The reasons in Hindi. English stays the original; every sentence the checks can write has a pattern here.

{0} is copied as it is (a number, a name, what Patram said); {0*} is translated as well. A sentence without a pattern stays English, and
tests/test_translate.py fails on it. The wording was written with an AI model and must be read by a Hindi speaker before it is relied on.
"""
from __future__ import annotations

import re
from functools import lru_cache

FIELDS = {
    "invoice number": "बिल नंबर", "invoice date": "बिल की तारीख", "seller name": "विक्रेता का नाम", "seller GSTIN": "विक्रेता का GSTIN", "buyer name": "खरीदार का नाम", "buyer GSTIN": "खरीदार का GSTIN",
    "place of supply": "आपूर्ति का स्थान", "taxable value": "कर योग्य मूल्य", "round off": "राउंड ऑफ", "grand total": "कुल राशि", "CGST": "CGST", "SGST": "SGST", "IGST": "IGST",
    "description": "विवरण", "HSN": "HSN", "quantity": "मात्रा", "unit price": "दर", "GST rate": "GST दर", "name": "नाम", "amount": "राशि", "total": "कुल", "subtotal": "उप-योग", "date": "तारीख",
    "cash paid": "नकद भुगतान", "card paid": "कार्ड से भुगतान", "change": "वापस दी गई राशि", "seller address": "विक्रेता का पता", "discount": "छूट", "tax": "कर", "service charge": "सेवा शुल्क", "rounding": "राउंडिंग",
    "gross weight kg": "कुल वजन (किलो)", "bag weight kg": "बोरी का वजन (किलो)", "net weight kg": "शुद्ध वजन (किलो)", "rate per quintal": "भाव प्रति क्विंटल", "deductions total": "कुल कटौती",
    "bag count": "बोरियों की संख्या", "kg per bag": "एक बोरी का वजन (किलो)", "amount paid": "भुगतान की गई राशि", "slip number": "पर्ची नंबर", "trader name": "व्यापारी का नाम", "farmer name": "किसान का नाम", "crop": "फसल", "amount to pay": "देय राशि",
}

# Longer sentences first: the first pattern that fits is taken.
REASONS = [
    ('{0*}. Asked for it alone, Patram says: "{1}"', '{0*}। सिर्फ़ यही पूछने पर Patram का जवाब: "{1}"'),
    ('Patram cannot read it: "{0}"', 'Patram इसे पढ़ नहीं पाया: "{0}"'),
    ("corrected: {0*}", "सुधारा गया: {0*}"),
    ("the paper is wrong: {0*}", "गलती कागज़ पर ही है: {0*}"),
    ("{0*}. It works if the weights are in quintals or the rate is per kg", "{0*}। अगर वजन क्विंटल में हो या भाव प्रति किलो हो तो हिसाब बैठ जाता है"),
    ("{0*}. It works if the rate is per 20 kg", "{0*}। अगर भाव प्रति 20 किलो हो तो हिसाब बैठ जाता है"),
    ("the paper does not add up: {0*}", "कागज़ का हिसाब ही सही नहीं बैठता: {0*}"),
    ("both readings agree, but the bill does not add up: {0*}", "दोनों बार यही पढ़ा गया, पर बिल का हिसाब सही नहीं बैठता: {0*}"),
    ("does not add up: {0*}", "हिसाब सही नहीं बैठता: {0*}"),
    ("does not fit: {0*}. The totals imply {1}, but both readings show {2}", "मेल नहीं खाता: {0*}। जोड़ के हिसाब से {1} होना चाहिए, पर दोनों बार {2} पढ़ा गया"),
    ("does not fit: {0*}. The totals imply {1}", "मेल नहीं खाता: {0*}। जोड़ के हिसाब से {1} होना चाहिए"),
    ("does not fit: {0*}. {1} fits every total and is in the second reading", "मेल नहीं खाता: {0*}। {1} हर जोड़ में सही बैठता है और दूसरी बार यही पढ़ा गया"),
    ("does not fit: {0*}. CGST/SGST half rate; the full rate fits every total", "मेल नहीं खाता: {0*}। यह CGST/SGST की आधी दर है; पूरी दर हर जोड़ में सही बैठती है"),
    ("does not fit: {0*}", "मेल नहीं खाता: {0*}"),
    ("{0*}; the last bills from this name had another one", "{0*}; इस नाम के पिछले बिलों पर दूसरा GSTIN था"),
    ('{0*}; almost the GSTIN of "{1}"', '{0*}; यह "{1}" के GSTIN से लगभग मिलता है'),
    ("not read; known from an earlier bill", "पढ़ा नहीं गया; पिछले बिल से मालूम है"),
    ("not the GSTIN this name had on an earlier bill: another branch, or a mistake", "पिछले बिल पर इस नाम का GSTIN दूसरा था: कोई और शाखा है, या गलती"),
    ('on an earlier bill this GSTIN belongs to "{0}"', 'पिछले बिल पर यह GSTIN "{0}" का है'),
    ("the same name and GSTIN that you compared with the GST portal", "नाम और GSTIN वही हैं जो आपने GST पोर्टल से मिलाए थे"),
    ("the GST portal answered that this GSTIN is invalid: compare the number with the paper; if it was read right, nobody is registered under it", "GST पोर्टल ने कहा कि यह GSTIN अमान्य है: नंबर को कागज़ से मिलाइए; अगर सही पढ़ा गया है, तो इस नंबर पर कोई पंजीकृत नहीं है"),
    ('this does not read like the portal\'s answer; copy everything from "Legal Name of Business" down to "Principal Place of Business"', 'यह पोर्टल का जवाब नहीं लगता; "Legal Name of Business" से "Principal Place of Business" तक सब कॉपी करें'),
    ("the portal's answer is about {0}, the bill says {1}: search for the bill's number, or the bill's number was misread", "पोर्टल का जवाब {0} के बारे में है, बिल पर {1} है: बिल वाला नंबर खोजें, या बिल का नंबर गलत पढ़ा गया है"),
    ('the pasted text does not show which GSTIN it is about; copy the line "GSTIN/UIN" as well', 'चिपकाए गए पाठ में यह नहीं दिखता कि यह किस GSTIN का है; "GSTIN/UIN" वाली लाइन भी कॉपी करें'),
    ("the bill's GSTIN was not read; the portal's answer is about {0}", "बिल का GSTIN पढ़ा नहीं गया; पोर्टल का जवाब {0} के बारे में है"),
    ('the name on the bill is the registered one: "{0}"', 'बिल पर वही नाम है जो पंजीकृत है: "{0}"'),
    ('this GSTIN is registered to "{0}" (trade name "{1}"), the bill says "{2}"', 'यह GSTIN "{0}" (व्यापार नाम "{1}") के नाम पंजीकृत है, बिल पर "{2}" लिखा है'),
    ('this GSTIN is registered to "{0}", the bill says "{1}"', 'यह GSTIN "{0}" के नाम पंजीकृत है, बिल पर "{1}" लिखा है'),
    ("the pasted text shows no name to compare", "चिपकाए गए पाठ में मिलाने के लिए कोई नाम नहीं है"),
    ("the registration is active", "पंजीकरण चालू (Active) है"),
    ("the registration was cancelled from {0}, and the bill is dated {1}: this seller may not charge GST on it", "पंजीकरण {0} से रद्द है, और बिल की तारीख {1} है: यह विक्रेता इस पर GST नहीं ले सकता"),
    ("the registration was cancelled from {0}; the bill is from before that day", "पंजीकरण {0} से रद्द है; बिल उससे पहले का है"),
    ("the registration is cancelled; compare the day of cancellation with the date of the bill", "पंजीकरण रद्द है; रद्द होने की तारीख बिल की तारीख से मिलाएँ"),
    ("the registration is suspended", "पंजीकरण निलंबित (Suspended) है"),
    ('the portal shows the status "{0}"', 'पोर्टल पर स्थिति "{0}" दिख रही है'),
    ('the pasted text shows no status; copy the line "GSTIN/UIN Status" as well', 'चिपकाए गए पाठ में स्थिति नहीं है; "GSTIN/UIN Status" वाली लाइन भी कॉपी करें'),
    ("registered from {0}, and the bill is dated {1}: before the registration", "पंजीकरण {0} से है, और बिल की तारीख {1} है: पंजीकरण से पहले की"),
    ("the portal lists a composition dealer, who must not charge GST, and this bill does", "पोर्टल के अनुसार यह कंपोज़िशन डीलर है, जो GST नहीं ले सकता, पर इस बिल में लिया गया है"),
    ("the same name and GSTIN as on an earlier bill you finished", "नाम और GSTIN वही हैं जो आपके पूरे किए हुए पिछले बिल पर थे"),
    ("you saved invoice {0} from this supplier before: do not enter or pay it twice", "इस विक्रेता का बिल {0} आप पहले सेव कर चुके हैं: इसे दोबारा न चढ़ाएँ और दोबारा भुगतान न करें"),
    ("the states of seller and buyer do not fit the kind of tax", "विक्रेता और खरीदार के राज्य कर के प्रकार से मेल नहीं खाते"),
    ("{0}'s GSTIN {1}: the check character does not fit", "GSTIN {1}: जाँच अक्षर सही नहीं है"),
    ('{0*}: "{1}" is not a number', '{0*}: "{1}" संख्या नहीं है'),
    ("{0*}: does not work out", "{0*}: हिसाब सही नहीं बैठता"),
    # GSTIN; where the reading came from is left out
    ("check character failed; the only valid reading [{0}]", "जाँच अक्षर सही नहीं था; यही एक मान्य पाठ मिला"),
    ("check character failed; the only valid runner-up [{0}]", "जाँच अक्षर सही नहीं था; Patram के दूसरे विकल्पों में यही एक मान्य है"),
    ("check character failed; several valid runners-up [{0}]", "जाँच अक्षर सही नहीं है; Patram के दूसरे विकल्पों में कई मान्य हैं"),
    ("check character failed; no valid reading found [{0}]", "जाँच अक्षर सही नहीं है; कोई मान्य पाठ नहीं मिला"),
    ("check character failed; {0} different valid readings [{1}]", "जाँच अक्षर सही नहीं है; {0} अलग-अलग मान्य पाठ मिले"),
    ("check character failed, yet both readings agree; perhaps {0} [{1}]", "जाँच अक्षर सही नहीं है, फिर भी दोनों बार यही पढ़ा गया; शायद {0}"),
    ("check character failed, and no reading shows a valid one; perhaps {0} [{1}]", "जाँच अक्षर सही नहीं है और कोई मान्य पाठ नहीं मिला; शायद {0}"),
    ("another reading gives a different valid GSTIN ({0}) [{1}]", "दूसरी बार एक और मान्य GSTIN पढ़ा गया ({0})"),
    ("valid, but read with probability {0} and not confirmed by the re-read [{1}]", "मान्य है, पर Patram का भरोसा सिर्फ़ {0} था और दूसरी बार पढ़ने से पुष्टि नहीं हुई"),
    ("check character wrong, or the second reading differs", "जाँच अक्षर सही नहीं है, या दूसरी बार कुछ और पढ़ा गया"),
    ("every reading shows {0}, and its check character is wrong", "हर बार {0} ही पढ़ा गया, और उसका जाँच अक्षर सही नहीं है"),
    ("this is the buyer's GSTIN; another one stands above the buyer's heading: {0}", "यह खरीदार का GSTIN है; खरीदार के शीर्षक के ऊपर दूसरा लिखा है: {0}"),
    ("this is the buyer's GSTIN; another one stands above the buyer's heading", "यह खरीदार का GSTIN है; खरीदार के शीर्षक के ऊपर दूसरा लिखा है"),
    ("the same GSTIN was read for seller and buyer", "विक्रेता और खरीदार दोनों के लिए एक ही GSTIN पढ़ा गया"),
    ("the only GSTIN read; it may be the buyer's", "यही एक GSTIN पढ़ा गया; यह खरीदार का हो सकता है"),
    ("states of seller and buyer do not match the tax type or place of supply", "विक्रेता और खरीदार के राज्य कर के प्रकार या आपूर्ति के स्थान से मेल नहीं खाते"),
    ("'{0}' is a place in the state of this party's GSTIN", "'{0}' इसी पक्ष के GSTIN वाले राज्य की जगह है, नाम का हिस्सा नहीं"),
    ("'{0}' is a place name", "'{0}' जगह का नाम है"),
    ("text after a comma: '{0}'", "अल्पविराम के बाद का हिस्सा: '{0}'"),
    # wrong on the paper
    ("line {0} prints {1} x {2} = {3}, but that makes {4}", "लाइन {0} में {1} x {2} = {3} छपा है, पर सही जवाब {4} है"),
    ("the lines add up to {0}, but the bill prints {1}", "लाइनों का जोड़ {0} है, पर बिल पर {1} छपा है"),
    ("value, tax and rounding add up to {0}, but the bill prints a total of {1}", "मूल्य, कर और राउंड ऑफ का जोड़ {0} है, पर बिल पर कुल {1} छपा है"),
    ("CGST is {0} and SGST is {1}; they must be equal", "CGST {0} है और SGST {1}; दोनों बराबर होने चाहिए"),
    ("the tax does not match the printed rates", "कर छपी हुई दर से मेल नहीं खाता"),
    ("an enlarged second look does not show the same, so Patram may have misread it", "बड़ा करके दोबारा देखने पर ऐसा नहीं दिखा, इसलिए हो सकता है Patram ने गलत पढ़ा हो"),
    ("the figures agree on {0}, but the amount in words is {1}", "अंकों में {0} है, पर शब्दों में राशि {1} है"),
    ("seller and buyer are in the same state ({0}), but the bill charges IGST", "विक्रेता और खरीदार एक ही राज्य ({0}) में हैं, पर बिल में IGST लगा है"),
    ("seller ({0}) and buyer ({1}) are in different states, but the bill charges CGST and SGST", "विक्रेता ({0}) और खरीदार ({1}) अलग-अलग राज्यों में हैं, पर बिल में CGST और SGST लगा है"),
    ("row {0} prints {1} = {2}, but that makes {3}; both readings agree", "लाइन {0} में {1} = {2} छपा है, पर सही जवाब {3} है; दोनों बार यही पढ़ा गया"),
    # no proof
    ("Patram hesitated here (probability {0}), and no sum can confirm it", "Patram को यहाँ पक्का भरोसा नहीं था ({0}), और कोई हिसाब इसकी पुष्टि नहीं कर सकता"),
    ("an enlarged second look does not show it, and no sum can confirm it", "बड़ा करके दोबारा देखने पर यह नहीं दिखा, और कोई हिसाब इसकी पुष्टि नहीं कर सकता"),
    ("read only once, and no sum can confirm it", "सिर्फ़ एक बार पढ़ा गया, और कोई हिसाब इसकी पुष्टि नहीं कर सकता"),
    ("read only once, and no sum confirms it", "सिर्फ़ एक बार पढ़ा गया, और किसी हिसाब से पुष्टि नहीं हुई"),
    ("no sum confirms it", "किसी हिसाब से इसकी पुष्टि नहीं हुई"),
    ("no sum covers it", "यह किसी हिसाब में नहीं आता"),
    ("its line amount is in doubt", "इस लाइन की राशि पर ही शक है"),
    ("Hindi digits; not every sum and the amount in words confirm it", "हिंदी अंक; हर हिसाब और शब्दों में लिखी राशि से पुष्टि नहीं हुई"),
    ("Hindi digits; no check covers this field", "हिंदी अंक; इसकी कोई जाँच नहीं है"),
    ("Hindi digits, and not every sum on the slip confirms them", "हिंदी अंक, और पर्ची का हर हिसाब इनकी पुष्टि नहीं करता"),
    ("Hindi name or description: nothing on the page can confirm it", "हिंदी नाम या विवरण: पेज पर कुछ भी इसकी पुष्टि नहीं कर सकता"),
    ("a name: nothing on the slip can confirm it", "नाम है: पर्ची पर कुछ भी इसकी पुष्टि नहीं कर सकता"),
    ("the sum works, but with another number that is in doubt", "हिसाब सही बैठता है, पर एक ऐसी संख्या के साथ जिस पर शक है"),
    ("the second reading does not show it on this line", "दूसरी बार पढ़ने पर यह इस लाइन में नहीं दिखा"),
    ("the second reading does not show it", "दूसरी बार पढ़ने पर यह नहीं दिखा"),
    ("the second reading shows {0}, a paisa away; a sum cannot tell these apart", "दूसरी बार {0} पढ़ा गया, जो बस एक-दो पैसे अलग है; जोड़ से यह फ़र्क पकड़ा नहीं जा सकता"),
    ("the second reading shows no such total; it may have been worked out, not read", "दूसरी बार पढ़ने पर ऐसा कोई जोड़ नहीं दिखा; हो सकता है यह पढ़ा नहीं, निकाला गया हो"),
    ("the second reading shows it, and it fits every sum of this row", "दूसरी बार यही पढ़ा गया, और यह इस लाइन के हर हिसाब में सही बैठता है"),
    ("it has a number in it that the second reading does not show", "इसमें एक संख्या है जो दूसरी बार पढ़ने पर नहीं दिखी"),
    ("the readings differ", "दोनों बार अलग-अलग पढ़ा गया"),
    ("the page shows more than one date", "पेज पर एक से ज़्यादा तारीखें हैं"),
    ("the page text shows no such line", "पेज के पाठ में ऐसी कोई लाइन नहीं है"),
    ("the page text shows {0} lines, this answer has {1}: a line is missing", "पेज के पाठ में {0} लाइनें हैं, इस जवाब में {1}: एक लाइन छूट गई है"),
    ("the other reading shows {0} lines, this one {1}: a line is missing", "दूसरी बार {0} लाइनें पढ़ी गईं, इस बार {1}: एक लाइन छूट गई है"),
    ("the page text shows {0} in this place", "पेज के पाठ में इस जगह {0} है"),
    ("quantity and price changed places against the table on the page", "पेज की तालिका के मुकाबले मात्रा और दर की जगह बदल गई है"),
    ("this is a credit note: it also prints the original invoice's number and date", "यह क्रेडिट नोट है: इस पर मूल बिल का नंबर और तारीख भी छपी है"),
    ("this is a debit note: it also prints the original invoice's number and date", "यह डेबिट नोट है: इस पर मूल बिल का नंबर और तारीख भी छपी है"),
    ("an HSN or SAC code has 4, 6 or 8 digits", "HSN या SAC कोड में 4, 6 या 8 अंक होते हैं"),
    ("differs from the amount in words", "शब्दों में लिखी राशि से अलग है"),
    ("it is not the sum of the confirmed lines", "यह पुष्ट लाइनों का जोड़ नहीं है"),
    ("breaks a sum the other rows keep", "जो हिसाब बाकी लाइनों में सही है, वह यहाँ टूट जाता है"),
    ("Patram marked it as unclear", "Patram ने इसे अस्पष्ट बताया"),
    ("the only number on the page that makes the sums work", "पेज पर यही एक संख्या है जिससे हिसाब सही बैठता है"),
    ("the only reading that makes every sum work", "यही एक पाठ है जिससे हर हिसाब सही बैठता है"),
    ("not on the slip; the other weights imply {0} kg", "पर्ची पर नहीं है; बाकी वजन के हिसाब से {0} किलो बनता है"),
    ("not on the slip, or not read", "पर्ची पर नहीं है, या पढ़ा नहीं गया"),
    ("not read", "पढ़ा नहीं गया"),
    ("not a number", "यह संख्या नहीं है"),
    # mandi slips: units and sizes
    ("the unit is in doubt: the amount fits another one", "इकाई पर शक है: राशि दूसरी इकाई से सही बैठती है"),
    ("converted to kg, but no sum confirms the unit", "किलो में बदला गया, पर किसी हिसाब से इकाई की पुष्टि नहीं हुई"),
    ("converted to kg: the slip gives another unit, and the sums work with it", "किलो में बदला गया: पर्ची पर दूसरी इकाई है, और हिसाब उसी से सही बैठता है"),
    ("converted to rupees per quintal: the slip gives another unit, and the sums work with it", "रुपये प्रति क्विंटल में बदला गया: पर्ची पर दूसरी इकाई है, और हिसाब उसी से सही बैठता है"),
    ("bags x weight of one bag is not the weight on the slip", "बोरियाँ x एक बोरी का वजन पर्ची के वजन के बराबर नहीं है"),
    ("the net weight is more than the total weight", "शुद्ध वजन कुल वजन से ज़्यादा है"),
    ("the bags weigh more than a tenth of the total", "बोरियों का वजन कुल वजन के दसवें हिस्से से ज़्यादा है"),
    ("that makes {0} kg for one empty bag", "इस हिसाब से एक खाली बोरी {0} किलो की हुई"),
    ("that makes {0} kg in one bag", "इस हिसाब से एक बोरी में {0} किलो हुआ"),
    ("one bag holds 5 to 150 kg", "एक बोरी में 5 से 150 किलो आता है"),
    ("{0} rupees per quintal is not a usual rate", "{0} रुपये प्रति क्विंटल सामान्य भाव नहीं है"),
    ("more than 30% of the amount is taken off", "राशि का 30% से ज़्यादा काटा गया है"),
    ("more is paid than the amount", "भुगतान राशि से ज़्यादा है"),
    # does the document make sense?
    ("this does not read like a bill", "यह बिल जैसा नहीं लगता"),
    ("no article and no total was found: this may not be a bill", "न कोई सामान मिला, न कुल राशि: शायद यह बिल नहीं है"),
    ('the page calls itself "{0}", not a bill', 'पेज खुद को "{0}" कहता है, बिल नहीं'),
    ('the page says "{0}"', 'पेज पर लिखा है: "{0}"'),
    ("a GST invoice must show this, and it was not found: {0*}", "GST बिल पर यह होना ज़रूरी है, पर नहीं मिला: {0*}"),
    ("there is no such day: {0}", "ऐसी कोई तारीख नहीं होती: {0}"),
    ("the date {0} is in the future", "तारीख {0} अभी आई ही नहीं है"),
    ("the date {0} is before GST began (1 July 2017)", "तारीख {0} GST शुरू होने (1 जुलाई 2017) से पहले की है"),
    ("the date {0} is more than 20 years ago", "तारीख {0} 20 साल से ज़्यादा पुरानी है"),
    ("HSN code {0} does not exist: there is no chapter {1}", "HSN कोड {0} होता ही नहीं: अध्याय {1} नहीं है"),
    ("service code {0} does not exist", "सेवा कोड {0} होता ही नहीं"),
    ("GSTIN {0} is an example number, not a real one", "GSTIN {0} उदाहरण वाला नंबर है, असली नहीं"),
    ("GSTIN {0} cannot exist: no PAN has {1} as its fourth letter", "GSTIN {0} हो ही नहीं सकता: किसी PAN का चौथा अक्षर {1} नहीं होता"),
    ("{0}% is not a GST rate", "{0}% GST की कोई दर नहीं है"),
    ("the total is zero", "कुल राशि शून्य है"),
    ("seller and buyer have the same GSTIN", "विक्रेता और खरीदार का GSTIN एक ही है"),
    ("the invoice number has {0} characters; GST allows 16", "बिल नंबर में {0} अक्षर हैं; GST में 16 तक ही हो सकते हैं"),
    # the same, from the pool of anomalies (anomalies.py)
    ("this is page {0} of {1}: the other pages belong to it", "यह {1} में से पेज {0} है: बाकी पेज भी इसी बिल के हैं"),
    ("the bill was cancelled", "यह बिल रद्द किया गया है"),
    ("this is the proof of a payment, not a bill", "यह भुगतान का सबूत है, बिल नहीं"),
    ('the seller seems to pay the customer: "{0}"', 'लगता है विक्रेता ग्राहक को पैसे दे रहा है: "{0}"'),
    ("the total is below zero, and this is no credit note", "कुल राशि शून्य से कम है, और यह क्रेडिट नोट नहीं है"),
    ("the change is more than the cash that was given", "लौटाए गए पैसे दिए गए नकद से ज़्यादा हैं"),
    ('the bill says "{0}", and {1} is still due', 'बिल पर "{0}" लिखा है, फिर भी {1} बाकी है'),
    ("the advance ({0}) is more than the total ({1})", "अग्रिम ({0}) कुल राशि ({1}) से ज़्यादा है"),
    ("total less advance would leave {0}, but the bill says {1}", "कुल राशि में से अग्रिम घटाने पर {0} बचता है, पर बिल पर {1} लिखा है"),
    ("the deductions are more than the sale", "कटौती बिक्री की राशि से ज़्यादा है"),
    ("the net weight is more than the gross weight", "शुद्ध वजन कुल वजन से ज़्यादा है"),
    ("the bill was due on {0}, before it was written", "भुगतान की आखिरी तारीख {0} है, जो बिल बनने से पहले की है"),
    ("sold after its expiry date ({0})", "एक्सपायरी तारीख ({0}) के बाद बेचा गया"),
    ("made on {0}, after its expiry or after the sale", "बनने की तारीख {0} है, जो एक्सपायरी या बिक्री के बाद की है"),
    ("the amount in words is {0}, the total {1}", "शब्दों में राशि {0} है, कुल राशि {1}"),
    ("the price {0} is above the printed MRP {1}", "कीमत {0} छपी हुई MRP {1} से ज़्यादा है"),
    ("the food licence (FSSAI) number {0} has {1} digits and starts with {2}; it must have 14 and start with 1 or 2: misprinted or misread", "खाद्य लाइसेंस (FSSAI) नंबर {0} में {1} अंक हैं और यह {2} से शुरू होता है; इसमें 14 अंक होने चाहिए और शुरुआत 1 या 2 से: छपाई या पढ़ने में गलती"),
    ("a food business, but no food licence (FSSAI) number on the bill; FSSAI's order of June 2021 asks for it on every bill", "खाने-पीने का कारोबार है, पर बिल पर खाद्य लाइसेंस (FSSAI) नंबर नहीं है; FSSAI के जून 2021 के आदेश के अनुसार यह हर बिल पर होना चाहिए"),
    ("GST is charged, but no GSTIN was found", "GST लिया गया है, पर कोई GSTIN नहीं मिला"),
    ("a bill of supply or a composition dealer must not charge GST, and this one does", "बिल ऑफ सप्लाई या कंपोज़िशन डीलर GST नहीं ले सकता, पर यहाँ लिया गया है"),
    ("the PAN {0} is not the one inside the seller's GSTIN", "PAN {0} विक्रेता के GSTIN के अंदर वाला PAN नहीं है"),
    ('the page gives orders to an AI reader: "{0}"', 'पेज AI को आदेश देता है: "{0}"'),
    ('the page says that the bank account has changed: "{0}"', 'पेज कहता है कि बैंक खाता बदल गया है: "{0}"'),
    ('a prize that costs a fee: "{0}"', 'इनाम के बदले फीस माँगी गई है: "{0}"'),
    ('the page asks for a password, a PIN or an OTP: "{0}"', 'पेज पासवर्ड, PIN या OTP माँगता है: "{0}"'),
    ('a threat to block an account: "{0}"', 'खाता बंद करने की धमकी: "{0}"'),
    ('a threat to cut the power or the line at once: "{0}"', 'बिजली या कनेक्शन तुरंत काटने की धमकी: "{0}"'),
    ('payment is asked for in gift cards or crypto: "{0}"', 'गिफ्ट कार्ड या क्रिप्टो में भुगतान माँगा गया है: "{0}"'),
    ('an authority threatens with arrest: "{0}"', 'किसी सरकारी विभाग के नाम पर गिरफ्तारी की धमकी: "{0}"'),
    ('the page wants an app for remote control, or a shared screen: "{0}"', 'पेज रिमोट कंट्रोल वाला ऐप या स्क्रीन शेयर करने को कहता है: "{0}"'),
    ('a promise of money that nobody can guarantee: "{0}"', 'ऐसी कमाई का वादा जिसकी गारंटी कोई नहीं दे सकता: "{0}"'),
    ('"we paid you too much, send it back": "{0}"', '"हमने ज़्यादा पैसे भेज दिए, वापस करो": "{0}"'),
    # the whole page
    ("{0} of {1} values need a look", "{1} में से {0} मान देखने हैं"),
    ("{0} values need a look", "{0} मान देखने हैं"),
    ("{0} of {1} values cannot be confirmed, the total among them", "{1} में से {0} मानों की पुष्टि नहीं हो सकती, कुल राशि की भी नहीं"),
    ("Patram's answer was cut off, so something may be missing", "Patram का जवाब बीच में कट गया, इसलिए कुछ छूट सकता है"),
    ("Patram gave no usable answer", "Patram से काम का जवाब नहीं मिला"),
    ("no usable reading", "पढ़ा हुआ कुछ भी काम का नहीं"),
    ("no item table was read", "सामान की तालिका पढ़ी नहीं गई"),
    # saving
    ("Some values are still open", "कुछ मान अभी बाकी हैं"),
    ("One of the entries is not a number", "एक जगह संख्या नहीं लिखी गई है"),
    ("The final values do not fit together", "अंतिम मान आपस में मेल नहीं खाते"),
    ("One of these bills was saved before", "इनमें से एक बिल पहले सेव हो चुका है"),
    ("Only GST invoices can go to Tally so far", "अभी सिर्फ़ GST बिल Tally में जा सकते हैं"),
    ("This is a credit note, not a purchase: enter it by hand", "यह क्रेडिट नोट है, खरीद नहीं: इसे हाथ से चढ़ाएँ"),
    ("This is a debit note, not a purchase: enter it by hand", "यह डेबिट नोट है, खरीद नहीं: इसे हाथ से चढ़ाएँ"),
    ("The invoice date is missing or not a date", "बिल की तारीख नहीं है या सही नहीं है"),
    ("The seller's name and the invoice number are needed", "विक्रेता का नाम और बिल नंबर ज़रूरी हैं"),
    ("Taxable value, tax and round off do not add up to the grand total: Tally would refuse the entry", "कर योग्य मूल्य, कर और राउंड ऑफ का जोड़ कुल राशि के बराबर नहीं है: Tally इसे नहीं लेगा"),
    # the sums
    ("line {0}: quantity x price", "लाइन {0}: मात्रा x दर"),
    ("lines add up to taxable value", "लाइनों का जोड़ = कर योग्य मूल्य"),
    ("tax matches the rates", "कर = दर के हिसाब से"),
    ("parts add up to grand total", "सब मिलाकर = कुल राशि"),
    ("CGST equals SGST", "CGST = SGST"),
    ("lines add up to the subtotal", "लाइनों का जोड़ = उप-योग"),
    ("lines add up to the total", "लाइनों का जोड़ = कुल"),
    ("subtotal and extras make the total", "उप-योग और बाकी मदें = कुल"),
    ("paid minus change is the total", "दिया गया पैसा - वापसी = कुल"),
    ("total weight - bags = net weight", "कुल वजन - बोरी = शुद्ध वजन"),
    ("net weight x rate = amount", "शुद्ध वजन x भाव = राशि"),
    ("amount - deductions = paid", "राशि - कटौती = भुगतान"),
    # last: a list of reasons, and a field of one line
    ("{0*}; {1*}", "{0*}; {1*}"),
    ("line {0}, {1*}", "लाइन {0}, {1*}"),
    ("line {0}, {1}", "लाइन {0}, {1}"),            # trade bills name their own columns
]


@lru_cache
def _patterns() -> list[tuple]:
    out = []
    for english, hindi in REASONS:
        rx = "".join(f"(?P<g{p[1]}>.+?)" if re.fullmatch(r"\{\d\*?\}", p) else re.escape(p) for p in re.split(r"(\{\d\*?\})", english))
        out.append((re.compile(rx, re.S), {p[1] for p in re.findall(r"\{\d\*\}", english)}, hindi))
    return out


@lru_cache(20000)
def to_hindi(text: str) -> str | None:
    """The sentence in Hindi; None if there is no pattern for it."""
    if text in FIELDS:
        return FIELDS[text]
    for rx, inner, hindi in _patterns():
        m = rx.fullmatch(text)
        if not m:
            continue
        parts = {n[1:]: to_hindi(v) if n[1:] in inner else v for n, v in m.groupdict().items()}
        if None not in parts.values():
            return re.sub(r"\{(\d)\*?\}", lambda x: parts[x[1]], hindi)
    return None


def with_hindi(x):
    """The answer for the demo page, with "hi" next to every object that has something to read: {"field", "why", "text", "refused", "paper"}."""
    if isinstance(x, list):
        return [with_hindi(v) for v in x]
    if not isinstance(x, dict):
        return x
    out = {k: with_hindi(v) if k != "memory" else v for k, v in x.items()}
    said = {k: to_hindi(x[k]) for k in ("field", "why", "text", "refused") if isinstance(x.get(k), str)}
    if isinstance(x.get("paper"), list):
        said["paper"] = [to_hindi(p) or p for p in x["paper"]]
    said = {k: v for k, v in said.items() if v}
    return out | {"hi": said} if said else out
