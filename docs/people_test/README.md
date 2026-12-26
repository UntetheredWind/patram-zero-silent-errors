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

    python scripts/make_people_test.py     # builds index.html
    python scripts/score_people.py         # reads results/people/*.json
