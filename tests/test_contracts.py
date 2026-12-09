import tempfile
import unittest
from pathlib import Path
from decimal import Decimal
import yaml
from jsonschema import ValidationError
from tab2strategy.adapters.translation.ossie import candidate, validate_candidate
from tab2strategy.application.reconciliation import compare
from tab2strategy.adapters.tableau.workbook_xml import parse_workbook


class ContractTests(unittest.TestCase):
    def test_reject_legacy_wrapper(self):
        with self.assertRaises(ValidationError):
            validate_candidate(
                {"semantic_model": [yaml.safe_load(candidate("finance_collections"))]}
            )

    def test_nonadditive_facts_excluded(self):
        for model, forbidden in [
            ("finance_collections", {"attainment", "collection_rate"}),
            ("itops_bau", {"avg_resolution_hours"}),
        ]:
            fields = yaml.safe_load(candidate(model))["datasets"][0]["fields"]
            self.assertFalse(forbidden & {f["name"] for f in fields})

    def test_comparison_contracts(self):
        cases = [
            ("id,x\n", "id,y\n"),
            ("id,x\n1,2\n", "id,x,y\n1,2,3\n"),
            ("id,x\n1,NaN\n", "id,x\n1,NaN\n"),
        ]
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a.csv", Path(d) / "b.csv"
            for source, target in cases:
                a.write_text(source)
                b.write_text(target)
                self.assertFalse(compare(a, b, ["id"])["passed"])
            for tolerance in [Decimal("-1"), Decimal("NaN"), Decimal("Infinity")]:
                with self.assertRaises(ValueError):
                    compare(a, b, ["id"], tolerance)

    def test_federated_object_graph_does_not_duplicate_physical_table(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "fixture.twb"
            p.write_text("""<workbook><datasources><datasource name="s">
              <connection class="federated"><named-connections><named-connection name="pg">
              <connection class="postgres" dbname="tab2strategy" password="secret"/>
              </named-connection></named-connections>
              <relation connection="pg" type="table" table="[public_data].[nyc311]"/>
              </connection><object-graph><objects><object><properties>
              <relation connection="pg" type="table" table="[public_data].[nyc311]"/>
              </properties></object></objects></object-graph>
              </datasource></datasources></workbook>""")
            result = parse_workbook(p)
            self.assertEqual(result["datasources"][0]["table"], "public_data.nyc311")
            self.assertEqual(result["datasources"][0]["connection"]["class"], "postgres")
            self.assertNotIn("physical_mapping", {f["type"] for f in result["risk_flags"]})
            self.assertNotIn("secret", str(result))

    def test_workbook_inventory_offline_only(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "fixture.twb"
            p.write_text("""<workbook version="test"><datasources><datasource name="s">
            <connection class="postgres" password="secret"/><relation type="table" table="[mart].[finance_vs_target]"/>
            <column name="[LOD]"><calculation formula="{FIXED [region]: SUM([collected])}"/></column>
            </datasource></datasources><worksheets><worksheet name="KPI"/></worksheets></workbook>""")
            result = parse_workbook(p)
            self.assertEqual(len(result["worksheets"]), 1)
            self.assertIn("lod", {f["type"] for f in result["risk_flags"]})
            self.assertNotIn("secret", str(result))


class NumericPrecisionEvidenceTests(unittest.TestCase):
    def test_rate_difference_is_reported_even_when_tolerance_accepts_it(self):
        from tab2strategy.application.reconciliation import compare
        from decimal import Decimal
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / "actual.csv"
            b = Path(d) / "reference.csv"
            a.write_text("key,rate\nx,0.1234567890\n")
            b.write_text("key,rate\nx,0.123456789049\n")
            accepted = compare(a, b, ["key"], Decimal("1e-10"))
            strict = compare(a, b, ["key"], Decimal("1e-12"))
            self.assertTrue(accepted["passed"])
            self.assertFalse(strict["passed"])
            self.assertEqual(Decimal(accepted["maximum_absolute_difference"]), Decimal("4.9e-11"))
