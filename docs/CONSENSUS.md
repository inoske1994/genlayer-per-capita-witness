# Consensus

This document explains what validators check, why the rule is shaped this way, and what it cannot catch.

## One rule, on every write

The contract has a single write method. `record` fetches three published tables, turns each figure into an integer, divides, and stores ten fields. The leader returns a JSON object. The validator fetches the same three tables itself, repeats the whole computation, and compares:

```python
return proposed == checked
```

That equality covers `year`, `geo`, `gdp_eur`, `population`, `derived_1e2`, `published_1e2`, `divergence_1e2`, `divergence_bp`, `verdict` and `source`. No field is decided by the leader alone, and nothing is merged across nodes. State is written only after `run_nondet` returns, so a disagreement leaves no record behind.

The caller supplies a year and a country code, both validated before the non deterministic block runs. The three URLs are built from those two values, so a leader cannot fetch a different country, a different year or a different definition than the one the record key names.

## Three fetches, one unit of consensus

This contract reads three documents in one method, which is a different shape from a single fetch contract. The rule is that the whole set is one computation: the validator re-reads all three and compares the final object, so a leader gains nothing by mixing a fresh product table with a stale population table, because the resulting derivation would not match the validator's own.

The three fetches were verified on the network before the contract was written, with a throwaway contract that fetched three different URLs inside one non deterministic block and confirmed each mock was reached. The linter then rejected the first draft, which wrapped the fetch in a helper function, because a `gl.nondet` call has to be reachable from the equivalence principle block. The helper was dissolved and the three calls were written inline. That is worth recording: the rule is not decoration, and it decided the shape of the code.

## One cell per reply

Each reply is a JSON-stat document with a single cell, because the request pins every dimension. A table that had, say, six countries in it would still produce a value at key zero, and that value would be a real number belonging to a country the caller did not ask about. Nothing about it would look wrong.

So every reply is checked before its figure is read: the dimension sizes must all be one and the value dictionary must hold exactly one entry. A reply that fails either check reverts the call. The same guard covers a publisher that started returning a two year range in one document.

This is the one place where consensus cannot help by itself. Two nodes that both misread a multi cell reply would agree with each other and both be wrong, so the guard has to prevent the misreading rather than detect it afterwards.

## No floats, and where rounding happens

The documents are parsed with `json.loads(body, parse_float=str, parse_int=str)`, so every figure arrives as text. `_to_1e2` splits that text at the decimal point and returns hundredths, rounding half up from up to six decimals. A product printed as `4254930.0` therefore becomes `425493000` hundredths of a million euros and then `4254930000000` euros, exactly, with no float ever created.

Two whole number checks follow, and they are checks rather than assumptions. The population must be a whole number of people and the per head figure must be a whole number of euros. If either arrived with a fraction, the contract reverts instead of rounding it, because a fractional population would quietly distort every later step while looking perfectly plausible.

The quotient is `gdp_eur * 100 // population`, which floors. The gap in basis points is computed on the absolute difference and then given its sign, so a negative gap does not inherit the floor behaviour of integer division on negative numbers. That choice matters: flooring a negative basis point figure would make small negative gaps report one unit further from zero than small positive ones.

The verdict bands are constants in the code, at 5 and 100 basis points. They are not caller inputs, which keeps the classification out of the caller's hands. Their status as a reading rather than a standard is stated in the README and repeated here: the raw cents and the raw basis points are stored, so a different reading can be applied to the record without trusting this one.

## Determinism boundaries

| Value | Deterministic | Under consensus |
| --- | --- | --- |
| the three responses | no | yes, through equality of every derived field |
| the three URLs | yes, built from validated inputs | yes |
| each figure in hundredths | yes, one rounding rule | yes |
| `gdp_eur` and `population` | yes, integer scaling with whole number checks | yes |
| `derived_1e2` | yes, integer division | yes |
| `divergence_1e2` and `divergence_bp` | yes, subtraction and sign handling | yes |
| `verdict` | yes, from the basis points | yes |
| caller inputs | yes, validated before any fetch | yes, part of the record key |

## What this rule stops

| Attempted by a leader | Stopped by |
| --- | --- |
| Report a per head figure the numbers do not support | the derivation is recomputed from the same three replies |
| Fetch a fresh product table and reuse an old population | the whole object is recomputed end to end |
| Swap the country or the year | both are inputs and both appear in the source string |
| Report a small gap where there is a large one | the gap in cents and the basis points are both compared |
| Choose a verdict band that suits the story | the bands are constants, and the verdict is recomputed |
| Round a fractional population away | a fractional population reverts the call |
| Read a multi cell reply as if it were one cell | every reply must pass the one cell check |
| Return a record from an earlier call | every field is recomputed from fresh fetches |
| Write anything when validators disagree | state is written only after `run_nondet` returns |

## What it cannot catch

One publisher is trusted for all three tables. Every node reads Eurostat, so if that host served a wrong figure consistently, the record would preserve the wrong arithmetic faithfully. Consensus here means agreement on what the publisher said, not agreement on what the number should have been. A second publisher of product, population and per head figures would close that gap and is not implemented.

The cause of the gap is not named. The live records fit the difference between an annual average population and a population on 1 January, and the signs of the three records match that explanation, but the contract measures a distance. It does not attribute it, and it cannot distinguish that cause from any other that produced the same number.

The bands are a reading, not a standard. Five and one hundred basis points are numbers chosen to separate what rounding explains from what it does not, and another reader might choose differently. Because the raw figures are stored, the disagreement is inspectable rather than hidden.

Revisions are invisible. All three tables are revised in practice, and the contract has no recheck method, so a record describes the tables as they stood when the transaction ran.

Precision is bounded by the publisher. The product carries one decimal of a million euros, so the euro figure is always a whole multiple of a hundred thousand and the derived cents land on a grid. A record cannot express a difference finer than that grid, which is far below the smallest band but worth knowing before reading the last cent.

The division floors. The derived figure can sit up to one cent below a rounded quotient. That is documented, tested, and inside every band, but it is not a rounding to nearest.

Definitions travel with the publisher. Population on 1 January is residents according to the publisher's registers, and product in current prices is nominal. The contract does not deflate, does not convert currencies and does not attempt a per worker or per hour figure.

Host trust rests on TLS. None of the three responses is signed and no signature is checked. The source string records which three tables were read, not that a particular server answered.

## Why exact equality and not a tolerance

Every stored field is an integer or a string that both nodes derive from the same three documents, and the interesting value here is a difference between two of them. A tolerance would allow the leader to be approximately right about a number whose whole purpose is to measure a difference exactly. Where rounding cannot be avoided it happens once, in a documented rule applied to the same digits by every node, before anything is compared.
