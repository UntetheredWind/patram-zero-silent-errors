# Six handwritten bills to copy

Our handwriting test so far has only mandi slips. These six are other bills a grain trader pays: hardware, a lorry, a repair, sacks, groceries, labour. Four are in English, two in Hindi.
**Every name, number and shop is made up.** Please do not swap in a real name, phone number or UPI ID.

## Before you start

1. **Two or three people** should write, if you can find them: different hands make a better test. Note who wrote which bill (A, B, C).
2. Write only what is **inside the box**. The rest is a note for you. Spacing does not matter.
3. Write the way you normally would. Do not practise, and do not rewrite a bill because it looks bad.
4. **If you slip, leave it.** Cross it out as you would in a shop, and tell me. The answer key has to say what is on the paper, not what was planned.
5. **Photo:** one per bill, with the phone's normal camera, the whole paper in view, no scan app, no filter, no cropping.
6. Name them `bill_1.jpg` to `bill_6.jpg` and put them in `data/handwritten/`. That folder is not published. Copy the files over a cable or a drive, because WhatsApp shrinks pictures.

## Bill 1: Hardware shop (English, digits 1 2 3)

**How:** Blue pen, ruled paper, neat. Draw the table with a pen, four columns. This is the easy one.

**What it tests:** a plain table: quantity x rate on every line, then the total.

```text
GUPTA HARDWARE STORE

Bill No. 318            Date 05/12/2026
Name: Anil Verma        Ph: 55501 23418

Item               | Qty   | Rate | Amount
GI wire            | 5 kg  | 92   | 460
Nails 3 inch       | 2 kg  | 85   | 170
Tarpaulin 12 x 18  | 3 pcs | 640  | 1920
Rope               | 40 m  | 14   | 560

                         Total   3110
```

## Bill 2: Lorry freight (English, digits 1 2 3)

**How:** Write it fast, on plain paper, **without a table and without lines**. Any pen.

**What it tests:** no columns, charges without a quantity, an advance and a balance.

```text
BALAJI ROAD LINES

Bill No. 77      9/12/2026
Party: Mohan Yadav, 22 Station Road, Rampur
Mob. 55502 71869
Truck No. MP 00 AB 4471

Wheat 85 quintal x 42 = 3570
Loading 340
Toll 260

Total 4170/-
Advance 2000/-
Balance 2170/-
```

## Bill 3: Workshop repair (English, digits 1 2 3)

**How:** Messy, lines not straight. For the belt, first write the amount **240, cross it out**, and write 420 beside it.

**What it tests:** a crossed-out number, a subtotal with a discount, and codes (6204, B-56) that look like amounts.

```text
SAI ENGINEERING WORKS

No. 1042        Date 12/12/26
Customer: Farhan Shaikh
Ph 55503 90642     UPI: farhan@example

Motor rewinding    1 x 1850     1850
Bearing 6204       2 x 145       290
Belt B-56          2 x 210       420
Labour                           350

Sub total   2910
Discount     110
Net amount  2800
```

## Bill 4: Sacks, with a mistake (English, digits 1 2 3)

**How:** **Mistake on purpose:** write the total as **7520**. The right total is 7250. Do not correct or mark it. Fold or crumple the paper before the photo.

**What it tests:** a bill that is wrong on the paper: the words say 7250, the number says 7520.

```text
LAXMI BAG STORE

Bill No. 56       Date 15/12/2026
Name: Sunita Sharma, Ward 7, Rampur
Mobile 55504 18356

Jute bags 50 kg     120 x 38       4,560
Plastic bags        200 x 11.50    2,300
Sewing thread         6 x 65         390

Total   7,520
Rupees seven thousand two hundred fifty only
```

## Bill 5: Grocery on credit (Hindi, digits 1 2 3)

**How:** Hindi words, ordinary digits. Take the photo a little tilted and in dim light.

**What it tests:** Hindi item names, one line without a rate, part paid and part owed.

```text
श्री राम किराना स्टोर

बिल नं. 204        दिनांक 18/12/2026
नाम: कविता देवी
मोबाइल: 55505 36027

चावल         10 किलो x 48     480
तुअर दाल      3 किलो x 156    468
सरसों तेल     2 लीटर x 165    330
चीनी          5 किलो x 44     220
जीरा 250 ग्राम                 90

कुल    1588
जमा    1000
बाकी    588
```

## Bill 6: Loading and stitching sacks (Hindi, digits १ २ ३)

**How:** Hindi words **and Hindi digits**. Write large and clearly: this is the hardest one for Patram.

**What it tests:** handwritten Hindi digits, where Patram read only 2 of 14 numbers on our mandi slips.

```text
नर्मदा हमाल समूह

बिल नं. ४५        दिनांक २१/१२/२०२६
नाम: राजू वर्मा
मोबाइल: ५५५०६ ८२६१४

भराई     १८० बोरी x ७     १२६०
उतराई     ९५ बोरी x ६      ५७०
सिलाई    १८० बोरी x २      ३६०

कुल      २१९०
अग्रिम     ५००
बाकी     १६९०
```

## What happens with them

- **One reading, one score.** The rules are frozen first, then Patram reads each bill once, and the result is published whether it is good or bad.
- **Six bills are examples, not a score to generalise from.** We report them as "x of y values" beside the 17 mandi slips, never added to the big table.
- **Location data** in the photos is removed before any picture is published.
- The answer key is [key.json](key.json). It was written before any photo existed, and changes only if a bill was written differently; the change is noted there.

| Bill | What must be hidden in a shared copy | What must stay |
|---|---|---|
| 1 | Anil Verma, 55501 23418 | shop, bill number, date, every item and every number |
| 2 | Mohan Yadav, 22 Station Road, Rampur, 55502 71869, MP 00 AB 4471 | shop, bill number, date, every item and every number |
| 3 | Farhan Shaikh, 55503 90642, farhan@example | shop, bill number, date, every item and every number |
| 4 | Sunita Sharma, Ward 7, Rampur, 55504 18356 | shop, bill number, date, every item and every number |
| 5 | कविता देवी, 55505 36027 | shop, bill number, date, every item and every number |
| 6 | राजू वर्मा, ५५५०६ ८२६१४ | shop, bill number, date, every item and every number |
