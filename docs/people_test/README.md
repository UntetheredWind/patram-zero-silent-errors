# A small test with people

**Question:** is checking only the marked values faster than checking everything, and do more errors stay in the books?

These rules were written on 26 December 2026, before anybody took the test.

## How it works
- Each person checks 10 synthetic invoices on a laptop, 5 in each way, with one practice bill before each way.
  - **Way A, check everything:** the values Patram read, with no marks. Compare all, correct the wrong ones.
  - **Way B, check the marked values:** the values after our checks. Only the marked ones have to be settled.
- The bills come from the 100 new invoices, drawn by chance: in each half 1 undamaged, 2 blurred, 2 photocopied, all with at least one value Patram read wrong. Bills without a misread
  are left out, so Way A has more errors to find here than on an average day.
- The halves are about equal: 128 and 131 values, 10 and 11 of them misread, 18 and 21 marked. The two pages that made us change our rules are left out. Today's rules mark one value more here than the frozen ones: a repaired GSTIN that was right.
- The person's number decides which way comes first and which half gets it, so that four people cover all four orders.
- The file gives no hint of the right answers, works without internet and sends nothing. The result file has a number, two yes or no answers, times and the values entered. No name.

## What is counted
1. Minutes per bill in each way, without the time the window was hidden.
2. Values in the final list that are not what the bill prints, and separately values left empty.

Every person who finishes is reported, one line each, and people who worked on the project are marked. Nobody is left out for being slow or wrong. With so few people this is a first
impression and no proof; we give no significance test.

**Known limits.** Way B gets no second check of the sums here, which our tool does have. In Way A nobody had marks at all; a person with a calculator may do better.

## Result, 28 December 2026: two people

| Person | on the project | handles bills at work | check everything: minutes per bill | wrong values left | left empty | check the marked values: minutes per bill | wrong values left | left empty |
|---|---|---|---|---|---|---|---|---|
| 1 | yes | yes | 2.8 | 8 | 9 | 0.9 | 3 | 10 |
| 4 | yes | no | 1.1 | 8 | 9 | 0.7 | 1 | 11 |

Checking only the marked values was faster for both (0.9 and 0.7 minutes a bill against 2.8 and 1.1) and left fewer wrong values in (3 and 1 against 8 and 8).

**What this is worth.** A first impression and no proof.
- Both people worked on the project. Nobody from outside took the test.
- The numbers 1 and 4 were a mistake of ours: with them both people checked everything on the same half of the bills and the marked values on the other half. So the way of working
  and the set of bills cannot be told apart here. Numbers 1 and 2 would have swapped the halves. The halves are about equal (10 and 11 misreads), which is all we can say.
- In "check everything" both people left 8 of the 10 misreads in, and person 4 changed almost nothing. That says how hard unmarked errors are to see, and also that neither person compared every value.
- Person 1 stopped after the first way and went on later, between two bills, as the rules allow.

    python scripts/make_people_test.py     # builds index.html
    python scripts/score_people.py         # reads results/people/*.json
