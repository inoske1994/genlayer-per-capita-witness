import json

CONTRACT = "contracts/per_capita_witness.py"
GDP_PATTERN = r".*nama_10_gdp.*"
POP_PATTERN = r".*demo_pjan.*"
HEAD_PATTERN = r".*nama_10_pc.*"


def table(value, sizes=None):
    return json.dumps(
        {
            "version": "2.0",
            "id": ["freq", "geo", "time"],
            "size": [1, 1, 1] if sizes is None else sizes,
            "value": {"0": value},
        }
    )


def install(direct_vm, gdp, pop, head):
    direct_vm.clear_mocks()
    direct_vm.mock_web(GDP_PATTERN, {"method": "GET", "status": 200, "body": gdp})
    direct_vm.mock_web(POP_PATTERN, {"method": "GET", "status": 200, "body": pop})
    direct_vm.mock_web(HEAD_PATTERN, {"method": "GET", "status": 200, "body": head})


def figures(gdp_meur, population, head_eur):
    return table(gdp_meur), table(population), table(head_eur)


def germany(direct_vm, direct_deploy, year=2023, geo="DE"):
    contract = direct_deploy(CONTRACT)
    gdp, pop, head = figures(4254930.0, 83118501, 51090)
    install(direct_vm, gdp, pop, head)
    return contract, contract.record(year, geo)


def pair(derived_cents, published_eur, population=2000000):
    """Build a GDP figure that makes the integer division land on derived_cents.

    The published product carries one decimal of a million, so the euro figure
    is always a whole multiple of a hundred thousand and derived cents land on
    multiples of five with this population.
    """
    gdp_eur = derived_cents * population // 100
    assert gdp_eur % 100000 == 0, gdp_eur
    gdp_meur = str(gdp_eur // 1000000) + "." + str(gdp_eur // 100000 % 10)
    return gdp_meur, population, published_eur


def test_records_the_derived_figure_and_the_gap(direct_vm, direct_deploy):
    contract, record_id = germany(direct_vm, direct_deploy)
    assert record_id == "1"

    stored = json.loads(contract.get_record("1"))
    assert stored["record_key"] == "2023|DE"
    entry = stored["per_capita"]
    assert entry["year"] == 2023
    assert entry["geo"] == "DE"
    assert entry["gdp_eur"] == 4254930000000
    assert entry["population"] == 83118501
    assert entry["derived_1e2"] == 5119113
    assert entry["published_1e2"] == 5109000
    assert entry["divergence_1e2"] == 10113
    assert entry["divergence_bp"] == 19
    assert entry["verdict"] == "DRIFTS"
    assert entry["source"] == "eurostat:nama_10_gdp+demo_pjan+nama_10_pc:2023:B1GQ:CP_MEUR"


def test_an_exact_match_is_reported_as_matching(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    gdp, pop, head = figures(30000.0, 1000000, 30000)
    install(direct_vm, gdp, pop, head)
    contract.record(2023, "AA")

    entry = json.loads(contract.get_record("1"))["per_capita"]
    assert entry["derived_1e2"] == 3000000
    assert entry["published_1e2"] == 3000000
    assert entry["divergence_1e2"] == 0
    assert entry["divergence_bp"] == 0
    assert entry["verdict"] == "MATCHES"


def test_a_large_gap_diverges(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    gdp, pop, head = figures(20.0, 500000, 39)
    install(direct_vm, gdp, pop, head)
    contract.record(2023, "MT")

    entry = json.loads(contract.get_record("1"))["per_capita"]
    assert entry["derived_1e2"] == 4000
    assert entry["divergence_1e2"] == 100
    assert entry["divergence_bp"] == 256
    assert entry["verdict"] == "DIVERGES"


def test_a_negative_gap_keeps_its_sign(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    gdp, pop, head = pair(9900, 100)
    install(direct_vm, table(float(gdp)), table(pop), table(head))
    contract.record(2023, "BG")

    entry = json.loads(contract.get_record("1"))["per_capita"]
    assert entry["divergence_1e2"] == -100
    assert entry["divergence_bp"] == -100
    assert entry["verdict"] == "DRIFTS"


def test_five_basis_points_still_matches(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    gdp, pop, head = pair(10005, 100)
    install(direct_vm, table(float(gdp)), table(pop), table(head))
    contract.record(2023, "AA")

    entry = json.loads(contract.get_record("1"))["per_capita"]
    assert entry["derived_1e2"] == 10005
    assert entry["divergence_bp"] == 5
    assert entry["verdict"] == "MATCHES"


def test_ten_basis_points_drift(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    gdp, pop, head = pair(10010, 100)
    install(direct_vm, table(float(gdp)), table(pop), table(head))
    contract.record(2023, "AA")

    entry = json.loads(contract.get_record("1"))["per_capita"]
    assert entry["divergence_bp"] == 10
    assert entry["verdict"] == "DRIFTS"


def test_one_hundred_basis_points_drift(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    gdp, pop, head = pair(10100, 100)
    install(direct_vm, table(float(gdp)), table(pop), table(head))
    contract.record(2023, "AA")

    entry = json.loads(contract.get_record("1"))["per_capita"]
    assert entry["divergence_bp"] == 100
    assert entry["verdict"] == "DRIFTS"


def test_a_hundred_and_five_basis_points_diverge(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    gdp, pop, head = pair(10105, 100)
    install(direct_vm, table(float(gdp)), table(pop), table(head))
    contract.record(2023, "AA")

    entry = json.loads(contract.get_record("1"))["per_capita"]
    assert entry["divergence_bp"] == 105
    assert entry["verdict"] == "DIVERGES"


def test_a_population_with_a_fraction_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, table(4254930.0), table(83118501.5), table(51090))
    with direct_vm.expect_revert("not a whole number of people"):
        contract.record(2023, "DE")


def test_a_per_head_figure_with_a_fraction_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, table(4254930.0), table(83118501), table(51090.25))
    with direct_vm.expect_revert("not a whole number of euros"):
        contract.record(2023, "DE")


def test_a_population_outside_the_range_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, table(4254930.0), table(500), table(51090))
    with direct_vm.expect_revert("outside the range"):
        contract.record(2023, "DE")


def test_a_product_outside_the_range_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, table(0.0), table(83118501), table(51090))
    with direct_vm.expect_revert("outside the range"):
        contract.record(2023, "DE")


def test_a_zero_per_head_figure_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, table(4254930.0), table(83118501), table(0))
    with direct_vm.expect_revert("not positive"):
        contract.record(2023, "DE")


def test_a_failing_product_host_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, table(4254930.0), table(83118501), table(51090))
    direct_vm.clear_mocks()
    direct_vm.mock_web(GDP_PATTERN, {"method": "GET", "status": 503, "body": "down"})
    with direct_vm.expect_revert("product host answered by status"):
        contract.record(2023, "DE")


def test_a_failing_population_host_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, table(4254930.0), table(83118501), table(51090))
    direct_vm.clear_mocks()
    direct_vm.mock_web(GDP_PATTERN, {"method": "GET", "status": 200, "body": table(4254930.0)})
    direct_vm.mock_web(POP_PATTERN, {"method": "GET", "status": 404, "body": "missing"})
    with direct_vm.expect_revert("population host answered by status"):
        contract.record(2023, "DE")


def test_a_reply_that_is_not_json_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, "<html>down</html>", table(83118501), table(51090))
    with direct_vm.expect_revert("product reply is not readable json"):
        contract.record(2023, "DE")


def test_a_reply_that_covers_several_cells_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, table(4254930.0, sizes=[1, 2, 1]), table(83118501), table(51090))
    with direct_vm.expect_revert("covers more than one cell"):
        contract.record(2023, "DE")


def test_a_reply_with_two_values_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    body = json.dumps({"id": ["geo"], "size": [1], "value": {"0": 1, "1": 2}})
    install(direct_vm, table(4254930.0), body, table(51090))
    with direct_vm.expect_revert("exactly one value"):
        contract.record(2023, "DE")


def test_a_malformed_figure_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    body = json.dumps({"id": ["geo"], "size": [1], "value": {"0": "4.2.5"}})
    install(direct_vm, body, table(83118501), table(51090))
    with direct_vm.expect_revert("more than one decimal point"):
        contract.record(2023, "DE")


def test_a_figure_with_too_many_decimals_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    body = json.dumps({"id": ["geo"], "size": [1], "value": {"0": "4.1234567"}})
    install(direct_vm, body, table(83118501), table(51090))
    with direct_vm.expect_revert("unusable fraction"):
        contract.record(2023, "DE")


def test_the_year_must_be_in_range(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, table(4254930.0), table(83118501), table(51090))
    with direct_vm.expect_revert("outside the range"):
        contract.record(1989, "DE")
    with direct_vm.expect_revert("outside the range"):
        contract.record(2101, "DE")


def test_a_lowercase_code_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, table(4254930.0), table(83118501), table(51090))
    with direct_vm.expect_revert("two letter country code"):
        contract.record(2023, "de")


def test_an_aggregate_code_is_rejected(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    install(direct_vm, table(4254930.0), table(83118501), table(51090))
    with direct_vm.expect_revert("two letter country code"):
        contract.record(2023, "EU27_2020")


def test_the_same_country_and_year_twice_is_rejected(direct_vm, direct_deploy):
    contract, _ = germany(direct_vm, direct_deploy)
    with direct_vm.expect_revert("already recorded"):
        contract.record(2023, "DE")


def test_two_countries_are_two_records(direct_vm, direct_deploy):
    contract = direct_deploy(CONTRACT)
    gdp, pop, head = figures(4254930.0, 83118501, 51090)
    install(direct_vm, gdp, pop, head)
    contract.record(2023, "DE")
    contract.record(2023, "AT")

    first = json.loads(contract.get_record("1"))["per_capita"]
    second = json.loads(contract.get_record("2"))["per_capita"]
    assert first["geo"] == "DE"
    assert second["geo"] == "AT"
    assert second["source"].startswith("eurostat:nama_10_gdp+demo_pjan+nama_10_pc:2023")
    assert contract.count() == 2


def test_the_views_report_the_stored_order(direct_vm, direct_deploy):
    contract, _ = germany(direct_vm, direct_deploy)
    assert contract.count() == 1
    assert contract.get_key(0) == "2023|DE"
    assert contract.get_key(1) == ""
    assert contract.get_key(-1) == ""
    assert contract.get_record("2") == "{}"
    assert contract.get_record("first") == "{}"
