# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""PerCapitaWitness: derive a figure from two tables, then check it against a third.

One country, one year, three published tables. The first gives gross domestic
product in current prices, the second gives the population on 1 January, and
the third gives the publisher's own figure for GDP per head.

The contract divides the first by the second in exact integers, and then records
how its own result compares with the third. The gap is real and it is not
rounding noise: the published per head figure is built on an annual average
population while the table read here counts the population on the first day of
the year, and in a country whose population grew the two cannot agree.

That means the interesting output is not the quotient, which anyone can compute,
but the documented distance between a figure derived from primary tables and
the figure the publisher derived itself. Every stored number is an integer:
euros for the product, people for the population, cents per person for both
per head figures, and basis points for the gap.

Validators re-read all three tables and must reproduce every field.
"""

from genlayer import *
import json

GDP_ENDPOINT = (
    "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/nama_10_gdp"
    "?format=JSON&lang=EN&na_item=B1GQ&unit=CP_MEUR&geo={geo}&time={year}"
)
POP_ENDPOINT = (
    "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/demo_pjan"
    "?format=JSON&lang=EN&sex=T&age=TOTAL&geo={geo}&time={year}"
)
HEAD_ENDPOINT = (
    "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/nama_10_pc"
    "?format=JSON&lang=EN&na_item=B1GQ&unit=CP_EUR_HAB&geo={geo}&time={year}"
)
SOURCE_PREFIX = "eurostat:nama_10_gdp+demo_pjan+nama_10_pc:"
FIRST_YEAR = 1990
LAST_YEAR = 2100
MIN_POPULATION = 1000
MAX_POPULATION = 2000000000
MIN_GDP_EUR = 1000
MAX_GDP_EUR = 100000000000000
ROUNDING_BP = 5
DRIFT_BP = 100
MAX_READ_DIGITS = 6


def _is_year(value: int) -> bool:
    return value >= FIRST_YEAR and value <= LAST_YEAR


def _is_country_code(value: str) -> bool:
    if len(value) != 2:
        return False
    return value.isalpha() and value.upper() == value


def _to_1e2(value: str) -> int:
    """Read a published number as an integer count of hundredths.

    A value such as 4254930.0 becomes 425493000 and a value such as 51090
    becomes 5109000, so every figure lands on the same scale without a float
    ever being created. Up to six decimals are read and rounded half up.
    """
    text = value.strip()
    if len(text) < 1 or len(text) > 20:
        raise gl.vm.UserError("a published figure is not a plain decimal: " + text)
    parts = text.split(".")
    if len(parts) > 2:
        raise gl.vm.UserError("a published figure has more than one decimal point: " + text)
    whole = parts[0]
    if len(whole) < 1 or not whole.isdigit():
        raise gl.vm.UserError("a published figure has no integer part: " + text)
    fraction = ""
    if len(parts) == 2:
        fraction = parts[1]
        if len(fraction) < 1 or len(fraction) > MAX_READ_DIGITS or not fraction.isdigit():
            raise gl.vm.UserError("a published figure has an unusable fraction: " + text)
    padding = fraction + "000000"
    read = int(whole) * 1000000 + int(padding[0:MAX_READ_DIGITS])
    return (read + 5000) // 10000


def _single(body: str, which: str) -> str:
    """Take the only value out of a one cell table, or refuse the reply."""
    try:
        data = json.loads(body, parse_float=str, parse_int=str)
    except Exception:
        raise gl.vm.UserError("the " + which + " reply is not readable json")
    if not isinstance(data, dict):
        raise gl.vm.UserError("the " + which + " reply is not a json object")
    if "value" not in data or "size" not in data:
        raise gl.vm.UserError("the " + which + " reply does not look like a table")
    sizes = data["size"]
    if not isinstance(sizes, list) or len(sizes) == 0:
        raise gl.vm.UserError("the " + which + " reply has no dimensions")
    index = 0
    while index < len(sizes):
        if int(sizes[index]) != 1:
            raise gl.vm.UserError("the " + which + " reply covers more than one cell")
        index = index + 1
    values = data["value"]
    if not isinstance(values, dict) or len(values) != 1:
        raise gl.vm.UserError("the " + which + " reply does not hold exactly one value")
    for key in values:
        return str(values[key])
    raise gl.vm.UserError("the " + which + " reply does not hold exactly one value")


def _url(template: str, geo: str, year: int) -> str:
    return template.replace("{geo}", geo).replace("{year}", str(year))


def _verdict(divergence_bp: int) -> str:
    size = divergence_bp
    if size < 0:
        size = -size
    if size <= ROUNDING_BP:
        return "MATCHES"
    if size <= DRIFT_BP:
        return "DRIFTS"
    return "DIVERGES"


def _reconcile(
    gdp_body: str,
    pop_body: str,
    head_body: str,
    year: int,
    geo: str,
) -> dict:
    gdp_text = _single(gdp_body, "product")
    pop_text = _single(pop_body, "population")
    head_text = _single(head_body, "per head")

    gdp_hundredths_meur = _to_1e2(gdp_text)
    population_hundredths = _to_1e2(pop_text)
    published_1e2 = _to_1e2(head_text)

    if population_hundredths % 100 != 0:
        raise gl.vm.UserError("the published population is not a whole number of people")
    if published_1e2 % 100 != 0:
        raise gl.vm.UserError("the published figure per head is not a whole number of euros")

    population = population_hundredths // 100
    if population < MIN_POPULATION or population > MAX_POPULATION:
        raise gl.vm.UserError("the published population is outside the range this contract reads")

    gdp_eur = gdp_hundredths_meur * 10000
    if gdp_eur < MIN_GDP_EUR or gdp_eur > MAX_GDP_EUR:
        raise gl.vm.UserError("the published product is outside the range this contract reads")
    if published_1e2 < 1:
        raise gl.vm.UserError("the published figure per head is not positive")

    derived_1e2 = gdp_eur * 100 // population
    divergence_1e2 = derived_1e2 - published_1e2
    size = divergence_1e2
    if size < 0:
        size = -size
    divergence_bp = size * 10000 // published_1e2
    if divergence_1e2 < 0:
        divergence_bp = -divergence_bp

    return {
        "year": year,
        "geo": geo,
        "gdp_eur": gdp_eur,
        "population": population,
        "derived_1e2": derived_1e2,
        "published_1e2": published_1e2,
        "divergence_1e2": divergence_1e2,
        "divergence_bp": divergence_bp,
        "verdict": _verdict(divergence_bp),
    }


class PerCapitaWitness(gl.Contract):
    next_id: u256
    records: TreeMap[str, str]
    order: DynArray[str]

    def __init__(self):
        self.next_id = u256(1)

    @gl.public.write
    def record(self, year: u32, geo: str) -> str:
        wanted_year = int(year)
        if not _is_year(wanted_year):
            raise gl.vm.UserError("year is outside the range this contract reads")
        if not _is_country_code(geo):
            raise gl.vm.UserError("geo must be a two letter country code such as DE")

        record_key = str(wanted_year) + "|" + geo
        if self.records.get(record_key, "") != "":
            raise gl.vm.UserError("this country and year are already recorded")

        gdp_url = _url(GDP_ENDPOINT, geo, wanted_year)
        pop_url = _url(POP_ENDPOINT, geo, wanted_year)
        head_url = _url(HEAD_ENDPOINT, geo, wanted_year)
        source = SOURCE_PREFIX + str(wanted_year) + ":B1GQ:CP_MEUR"

        def leader_fn() -> str:
            gdp_response = gl.nondet.web.get(gdp_url)
            if gdp_response.status != 200:
                raise gl.vm.UserError(
                    "the product host answered by status " + str(gdp_response.status)
                )
            pop_response = gl.nondet.web.get(pop_url)
            if pop_response.status != 200:
                raise gl.vm.UserError(
                    "the population host answered by status " + str(pop_response.status)
                )
            head_response = gl.nondet.web.get(head_url)
            if head_response.status != 200:
                raise gl.vm.UserError(
                    "the per head host answered by status " + str(head_response.status)
                )

            gdp_body = gdp_response.body.decode("utf-8", "replace")
            pop_body = pop_response.body.decode("utf-8", "replace")
            head_body = head_response.body.decode("utf-8", "replace")

            summary = _reconcile(gdp_body, pop_body, head_body, wanted_year, geo)
            summary["source"] = source

            return json.dumps(summary, sort_keys=True)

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

        result = json.loads(gl.vm.run_nondet(leader_fn, validator_fn))

        record_id = str(int(self.next_id))
        record = {"id": record_id, "record_key": record_key, "per_capita": result}
        self.records[record_key] = json.dumps(record, sort_keys=True)
        self.order.append(record_key)
        self.next_id = u256(int(self.next_id) + 1)
        return record_id

    @gl.public.view
    def get_record(self, record_id: str) -> str:
        index = record_id.strip()
        if not index.isdigit():
            return "{}"
        position = int(index) - 1
        if position < 0 or position >= len(self.order):
            return "{}"
        return self.records.get(self.order[position], "{}")

    @gl.public.view
    def count(self) -> u32:
        return len(self.order)

    @gl.public.view
    def get_key(self, position: int) -> str:
        if position < 0 or position >= len(self.order):
            return ""
        return self.order[position]
