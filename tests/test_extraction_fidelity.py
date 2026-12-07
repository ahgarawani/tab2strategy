from pathlib import Path
import tempfile, unittest
from stc_migration.adapters.tableau.workbook_xml import parse_workbook
from stc_migration.adapters.translation.semantic_compiler import normalize


class ExtractionTests(unittest.TestCase):
    def test_layout_format_filter_and_parameter_defaults_survive_extraction(self):
        xml = """<workbook><datasources><datasource name="ds"><connection class="postgres"><relation type="table" table="[x].[y]"/></connection><column name="[amount]" datatype="real" role="measure" default-format="c2"/></datasource><datasource name="Parameters"><column name="[Threshold]" datatype="integer" param-domain-type="range" value="25"><range min="0" max="100"/></column></datasource></datasources><worksheets><worksheet name="Chart"><table><style><style-rule element="mark"><format attr="mark-color" value="#123456"/></style-rule></style><view><filter class="categorical" column="[ds].[none:group:nk]"><groupfilter function="member" level="[none:group:nk]" member="&quot;North&quot;"/></filter></view></table></worksheet></worksheets><dashboards><dashboard name="Dashboard"><size minwidth="1600" minheight="900"/><zones><zone id="1" x="0" y="0" w="100000" h="100000"><zone id="2" name="Chart" x="0" y="0" w="50000" h="100000"/></zone></zones></dashboard></dashboards></workbook>"""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.twb"
            p.write_text(xml)
            inv = parse_workbook(p)
            ir = normalize(inv)
        self.assertEqual(ir.fields[0].default_format, "c2")
        self.assertEqual(ir.parameters[0]["default"], "25")
        self.assertEqual(inv["dashboards"][0]["desktop_zones"][0]["children"][0]["w"], "50000")
        self.assertEqual(inv["worksheets"][0]["styles"][0]["formats"][0]["value"], "#123456")
        self.assertEqual(
            inv["worksheets"][0]["filter_details"][0]["members"][0]["member"], '"North"'
        )
