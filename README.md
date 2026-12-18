# PerCapitaWitness

A GenLayer Intelligent Contract that derives a figure from two published tables and records how far its own result sits from the figure the publisher derived itself. One country, one year, three tables: product in current prices, population on 1 January, and the published figure per head. Everything is stored as integers: euros, people, cents per person, and basis points for the gap.

## What it records

A `record` fixes a year and a two letter country code, then reads all three tables for that cell:

```json
{
  "id": "1",
  "record_key": "2023|DE",
  "per_capita": {
    "year": 2023,
    "geo": "DE",
    "gdp_eur": 4254930000000,
    "population": 83118501,
    "derived_1e2": 5119113,
    "published_1e2": 5109000,
    "divergence_1e2": 10113,
    "divergence_bp": 19,
    "verdict": "DRIFTS",
    "source": "eurostat:nama_10_gdp+demo_pjan+nama_10_pc:2023:B1GQ:CP_MEUR"
  }
}
```

The two per head numbers are in cents, so `5119113` is 51,191.13 euros and `5109000` is 51,090.00. `divergence_1e2` is the raw difference in cents and `divergence_bp` is the same gap in basis points of the published figure.

| Method | Question it answers | Outcomes |
| --- | --- | --- |
| `record(year, geo)` | What does the division give, and how far is it from the published figure? | `MATCHES`, `DRIFTS` or `DIVERGES` |
| `get_record(record_id)` | What was stored for this record? | the JSON above, or `{}` |
| `count()` | How many records exist? | a number |
| `get_key(position)` | Which country and year sit at this position? | a key such as `2023\|DE`, or an empty string |

## Why divide two tables to check a third

The quotient is easy and uninteresting: anyone can divide one number by another. What is not obvious is whether the resulting figure is the same one a statistical office would publish, and if it is not, by how much and in which direction.

Two published tables do not contain the answer. The product table gives a total, the population table gives a count, and the per head figure that follows from them exists in neither. The publisher also maintains a third table with its own per head figure. Putting the derived number next to the published one turns a routine division into a check with a measurable result.

The gap is not zero, and it is not a mistake in either table. The published figure per head is built on an annual average population, while `demo_pjan` counts the population on the first day of the year. In a country that grew, the first of January figure is smaller than the average, so dividing by it produces a higher figure per head. In a country that shrank, the opposite happens.

The live records show both directions. Malta, whose population grew quickly, sits 213 basis points above the published figure. Bulgaria, whose population fell, sits 41 cents below it, which rounds to zero basis points. Germany sits in between at 19 basis points. A reader who knows the two population definitions can predict the sign of each record, which is the test of whether a record is describing something real.

The verdict bands are fixed in the contract and not chosen by the caller: within 5 basis points is `MATCHES`, up to 100 is `DRIFTS`, above that is `DIVERGES`. Those numbers are a documented reading of what rounding can explain, and the two numbers behind them, the raw cents and the basis points, are stored so a reader can apply a different reading without trusting this one.

## Consensus design

There is no language model in this contract. The only non deterministic step is three HTTP fetches, and everything after them is parsing and integer arithmetic.

`record` runs inside `gl.vm.run_nondet`. The leader fetches the product table, the population table and the per head table, checks each reply, divides, and returns a JSON object. The validator fetches the same three tables itself, repeats the whole computation, and accepts only on full equality:

```python
def validator_fn(leaders_res) -> bool:
    if not isinstance(leaders_res, gl.vm.Return):
        return False
    try:
        proposed = json.loads(leaders_res.calldata)
        checked = json.loads(leader_fn())
    except Exception:
        return False
    if not isinstance(proposed, dict):
        return False
    return proposed == checked
```

Every field is inside that comparison: both inputs, the product in euros, the population, both per head figures in cents, the gap in cents, the gap in basis points, the verdict and the source name. No field is decided by the leader alone.

Three fetches in one method is the part that needed checking before the contract was written. A small throwaway contract on the network confirmed that several `gl.nondet.web.get` calls inside one non deterministic block each reach their own URL, and that a validator repeating all three sees the same three replies. The linter also had its say: a helper that wrapped the fetch had to be dissolved so that every `gl.nondet` call sits inside the block the equivalence principle covers.

Each reply is a table with exactly one cell, so the contract checks that before reading: every dimension must have size one and the value dictionary must hold exactly one entry. A reply that covered six countries at once would otherwise be read as the first cell and would look plausible.

The figures arrive as JSON numbers and would become floats, so the document is parsed with `json.loads(body, parse_float=str, parse_int=str)` and every figure enters as text. `_to_1e2` splits that text at the decimal point to produce hundredths, rounding half up from up to six decimals. A product printed as `4254930.0` becomes `425493000` hundredths of a million euros, which is `4254930000000` euros. The published population and the published per head figure must then be whole numbers, which the contract checks rather than assumes, because a fractional population would silently distort every later step.

The division is `gdp_eur * 100 // population`, which floors by definition, and the gap in basis points is computed on the absolute difference and then given its sign, so a negative gap does not inherit the floor behaviour of integer division on negative numbers.

Sixteen paths revert instead of writing: a figure that is not a plain decimal, a reply that is not readable JSON, a reply that is not a JSON object, a reply that does not look like a table, a reply with no dimensions, a reply covering more than one cell, a reply without exactly one value, a population that is not a whole number of people, a per head figure that is not a whole number of euros, a population outside the range the contract reads, a product outside that range, a per head figure that is not positive, a year outside 1990 to 2100, a country code that is not two uppercase letters, a country and year that are already recorded, and any of the three hosts answering with an error status.

## Live runs on Studionet

Chain `61999`, contract [`0x97Ef707EEdb26BeEDEF5038675B2492175FbddF9`](https://explorer-studio.genlayer.com/address/0x97Ef707EEdb26BeEDEF5038675B2492175FbddF9), deployer `0x264465Ee4bCe6E6ba6be6c976dE8CfccA2148B09`. Every call used 0 GEN in execution mode `Normal (Full Consensus)`.

| Step | Transaction | Consensus | Result |
| --- | --- | --- | --- |
| Deploy | [`0x4763a387...6d7ab59b9`](https://explorer-studio.genlayer.com/tx/0x4763a387750a10f4a221ca5999022b3ebf944150ca7dfe6a6f9b09d6d7ab59b9) | Finalized, 3 of 5 agree, none against | contract created |
| `record` 2023, `DE` | [`0x5a3d42c9...85501783d`](https://explorer-studio.genlayer.com/tx/0x5a3d42c9c5e0822ad679c46b09bb009672c97350f6fe947738bd63485501783d) | Finalized, 3 of 5 agree, none against | record `1`, 19 basis points, `DRIFTS` |
| `record` 2023, `BG` | [`0xa026ea37...96e7e8dcc5`](https://explorer-studio.genlayer.com/tx/0xa026ea3734ebbdd06c444ab6581ce7c7fc046f57810b095e66c94396e7e8dcc5) | Finalized, 3 of 5 agree, none against | record `2`, 0 basis points, `MATCHES` |
| `record` 2023, `MT` | [`0xd0f23ff4...fdea124e`](https://explorer-studio.genlayer.com/tx/0xd0f23ff4e13f2f98a4d0ad4db39e50f6a00cf055d5038ddea16b434bfdea124e) | Finalized, 3 of 5 agree, none against | record `3`, 213 basis points, `DIVERGES` |

The three records cover the three verdicts and, more usefully, the two signs.

Bulgaria's gap is negative 41 cents. The derived figure is 14,749.59 euros and the published figure is 14,750.00, so the division came out below what the publisher reported, which is what a falling population produces when the population table is taken on 1 January.

Malta's gap is positive 806.47 euros, on a published figure of 37,810, which is 213 basis points and a third verdict. Germany is the middle case at 101.13 euros on 51,090, or 19 basis points, reported as a drift rather than a match and not as a divergence.

## Deploy and call

1. In [Studio](https://studio.genlayer.com), paste `contracts/per_capita_witness.py` and deploy with `Normal (Full Consensus)`.
2. Call `record` with `2023` and `DE`. It returns `1` after roughly 20 to 90 seconds, a little longer than a single fetch contract because three replies are read.
3. Call `record` with `2023` and `BG`, then `2023` and `MT`, to see the negative and the large positive gap.
4. Read `get_record("1")`, `count()`, or `get_key(0)`.

| Argument | Rule |
| --- | --- |
| `year` | A whole number from 1990 to 2100. It selects which year of all three tables is read |
| `geo` | Exactly two uppercase letters, for example `DE`. Aggregates such as `EU27_2020` are refused |

The three tables are fixed in the contract: product `B1GQ` in current prices in millions of euros, population on 1 January, and the per head figure in euros per head. Fixing them is deliberate. The promise is about one specific three way reconciliation, and a contract that let the caller choose the numerator, the denominator and the check would be a calculator rather than a witness.

## Tests

```
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest tests/direct -q
```

26 direct mode tests, all passing on the code that is deployed. They cover the full record of the German case, an exact match, a large divergence, a negative gap keeping its sign, all three verdict boundaries (5 and 10 basis points for the low band, 100 and 105 for the edge of the middle band), a fractional population, a fractional per head figure, a zero per head figure, out of range population and product, a failing product host, a failing population host, a reply that is not JSON, a reply covering several cells, a reply with two values, a malformed figure, too many decimals, the year range, a lowercase code, an aggregate code, duplicate rejection, two countries as two records, and the three views.

One test fixture had to be rebuilt. The published product carries one decimal of a million euros, so the derived cents land on multiples of five with a two million population, and a test that asked for six basis points was asking for a number the source cannot express. The fixture now lands on ten, and the boundary cases are covered at five, one hundred and one hundred and five.

Direct mode replaces the three hosts with captured bodies. It proves the parsing, the division and the validator rule, not that five validators agree. The live table above is the evidence for the network side.

## What this does not prove

- The contract reads one publisher for all three tables. If Eurostat served a wrong figure to every validator, the record would preserve the wrong arithmetic faithfully. A second publisher of the same three series would close that gap and is not implemented.
- The gap has a cause the contract does not name. Annual average population against population on 1 January is the explanation that fits the three live records, but the contract only measures the distance; it does not attribute it.
- A small gap is not a proof of correctness and a large gap is not a proof of error. `MATCHES` means the two numbers agree within five basis points, which is exactly what it says and nothing more.
- Population estimates are revised, and a revision moves this record. Nothing here detects a later change to any of the three tables.
- The population table counts residents on 1 January and the geography is whatever the publisher means by the country code. Cross border workers, students abroad and register clean-ups are all inside that definition and outside the contract.
- One product definition, one price basis, one currency. The contract does not deflate, does not convert currencies and does not offer a per hour or per worker figure.
- The verdict bands are a fixed reading written into the code. They are not a standard and not a tolerance agreed with anyone, and a reader who wants a different reading can compute it from the stored cents and basis points.
- The division floors. In the last cent the derived figure is up to one cent below a rounded quotient, which is far inside the smallest band and is documented rather than hidden.
- The three replies must each hold exactly one cell. A publisher that started returning a range of years in one reply would trip that guard rather than being read as the first year.
- Host trust rests on TLS. None of the three responses is signed and the contract checks no signature.

More detail, including what the consensus rule cannot catch, is in [docs/CONSENSUS.md](docs/CONSENSUS.md).

## Layout

```
contracts/per_capita_witness.py   the contract, one file, only json imported
tests/direct/                     26 direct mode tests
docs/CONSENSUS.md                 consensus rule, threat table, and its limits
requirements-dev.txt              pinned test toolchain
```

## Data

Three Eurostat tables, all read from `ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data` with `format=JSON` and `lang=EN`: `nama_10_gdp` for `B1GQ` in `CP_MEUR`, `demo_pjan` for `T` and `TOTAL` in persons, and `nama_10_pc` for `B1GQ` in `CP_EUR_HAB`. Each reply is JSON-stat with a `value` dictionary; a pinned country and year leave exactly one cell in each. The 2023 German cells are 4254930.0 million euros, 83118501 people and 51090 euros per head. All three tables are free to read and need no key.

MIT licensed.
