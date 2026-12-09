"""import-extract: plan a packaged workbook's extract as PostgreSQL, and rewrite the copy."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch
import zipfile

from tab2strategy.adapters.tableau import extract_import
from tab2strategy.adapters.tableau.workbook_xml import parse_workbook
from tab2strategy.adapters.warehouse import databases
from tab2strategy.domain.workbook import normalize

try:
    import tableauhyperapi  # noqa: F401

    HYPER = True
except ImportError:
    HYPER = False

WORKBOOK = """<?xml version='1.0' encoding='utf-8' ?>
<workbook version='18.1'>
  <datasources>
    <datasource caption='Grid Extract' inline='true' name='federated.abc' version='18.1'>
      <connection class='federated'>
        <named-connections>
          <named-connection caption='Power Grid' name='hyper.xyz'>
            <connection authentication='auth-none' class='hyper' dbname='Data/grid.hyper' username='tableau_internal_user' />
          </named-connection>
        </named-connections>
        <_.fcp.ObjectModelEncapsulateLegacy.false...relation connection='hyper.xyz' name='Extract' table='[Extract].[Extract]' type='table' />
        <_.fcp.ObjectModelEncapsulateLegacy.true...relation connection='hyper.xyz' name='Extract' table='[Extract].[Extract]' type='table' />
        <metadata-records>
          <metadata-record class='column'>
            <remote-name>Request ID</remote-name>
            <local-name>[Request ID]</local-name>
            <parent-name>[Extract]</parent-name>
            <local-type>string</local-type>
          </metadata-record>
          <metadata-record class='column'>
            <remote-name>Work Center</remote-name>
            <local-name>[Work Center]</local-name>
            <parent-name>[Extract]</parent-name>
            <local-type>string</local-type>
          </metadata-record>
          <metadata-record class='column'>
            <remote-name>Days to Complete</remote-name>
            <local-name>[Days to Complete]</local-name>
            <parent-name>[Extract]</parent-name>
            <local-type>integer</local-type>
          </metadata-record>
          <metadata-record class='column'>
            <remote-name>Is it done?</remote-name>
            <local-name>[Is it done?]</local-name>
            <parent-name>[Extract]</parent-name>
            <local-type>string</local-type>
          </metadata-record>
        </metadata-records>
      </connection>
      <column datatype='string' name='[Request ID]' role='dimension' type='nominal' />
      <column datatype='integer' name='[Days to Complete]' role='measure' type='quantitative' />
      <column caption='Done?' datatype='string' name='[Is it done?]' role='dimension' type='nominal' />
      <column caption='Average days' datatype='real' name='[Calculation_1]' role='measure' type='quantitative'>
        <calculation class='tableau' formula='AVG([Days to Complete])' />
      </column>
      <column caption='Open share' datatype='real' name='[Calculation_2]' role='measure' type='quantitative'>
        <calculation class='tableau' formula='AVG(IF [Is it done?] = &quot;N&quot; THEN 1 ELSE 0 END)' />
      </column>
    </datasource>
  </datasources>
  <worksheets>
    <worksheet name='Days by work center'>
      <table>
        <view>
          <datasources><datasource caption='Grid Extract' name='federated.abc' /></datasources>
          <datasource-dependencies datasource='federated.abc'>
            <column-instance column='[Work Center]' derivation='None' name='[none:Work Center:nk]' pivot='key' type='nominal' />
          </datasource-dependencies>
        </view>
        <rows>[federated.abc].[none:Work Center:nk]</rows>
        <cols>[federated.abc].[usr:Calculation_1:qk]</cols>
      </table>
    </worksheet>
  </worksheets>
</workbook>
"""


# A classic extract: the connection names the original Excel file, and the packaged
# extract, recorded under an absolute macOS path, holds Tableau's copy of it.
CLASSIC = (
    WORKBOOK.replace(
        """<named-connection caption='Power Grid' name='hyper.xyz'>
            <connection authentication='auth-none' class='hyper' dbname='Data/grid.hyper' username='tableau_internal_user' />""",
        """<named-connection caption='Grid sheet' name='excel-direct.q1'>
            <connection class='excel-direct' filename='C:/Users/someone/Downloads/grid.xlsx' />""",
    )
    .replace(
        """<_.fcp.ObjectModelEncapsulateLegacy.false...relation connection='hyper.xyz' name='Extract' table='[Extract].[Extract]' type='table' />
        <_.fcp.ObjectModelEncapsulateLegacy.true...relation connection='hyper.xyz' name='Extract' table='[Extract].[Extract]' type='table' />""",
        """<relation connection='excel-direct.q1' name='Grid' table='[Grid$]' type='table' />""",
    )
    .replace("<parent-name>[Extract]</parent-name>", "<parent-name>[Grid]</parent-name>")
    .replace(
        """      <column datatype='string' name='[Request ID]'""",
        """      <extract count='-1' enabled='true' units='records'>
        <connection access_mode='readonly' class='hyper' dbname='/var/folders/7k/T/tableau-temp/abc/Data/Extracts/grid.hyper' schema='Extract' tablename='Extract'>
          <relation name='Extract' table='[Extract].[Extract]' type='table' />
        </connection>
      </extract>
      <column datatype='string' hidden='true' name='[Not extracted]' role='dimension' type='nominal' />
      <column datatype='string' name='[Request ID]'""",
    )
)


def make_twbx(folder, workbook=WORKBOOK, member="Data/grid.hyper"):
    from tableauhyperapi import (
        Connection,
        CreateMode,
        HyperProcess,
        Inserter,
        SqlType,
        TableDefinition,
        TableName,
        Telemetry,
    )

    hyper_file = folder / "grid.hyper"
    table = TableDefinition(
        TableName("Extract", "Extract"),
        [
            TableDefinition.Column("Request ID", SqlType.text()),
            TableDefinition.Column("Work Center", SqlType.text()),
            TableDefinition.Column("Days to Complete", SqlType.big_int()),
            TableDefinition.Column("Is it done?", SqlType.text()),
        ],
    )
    with (
        HyperProcess(
            Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU, parameters={"log_dir": str(folder)}
        ) as hyper,
        Connection(hyper.endpoint, str(hyper_file), CreateMode.CREATE_AND_REPLACE) as c,
    ):
        c.catalog.create_schema("Extract")
        c.catalog.create_table(table)
        with Inserter(c, table) as rows:
            rows.add_rows([["R1", "North", 3, "Y"], ["R2", "South", None, "N"]])
            rows.execute()
    path = folder / "Grid Review.twbx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Grid Review.twb", workbook)
        archive.write(hyper_file, member)
        archive.writestr("Image/logo.png", b"png")
    return path


class NamingTests(TestCase):
    def test_plain_names(self):
        self.assertEqual(
            extract_import.identifier("Is a renewable installation?"), "is_a_renewable_installation"
        )
        self.assertEqual(extract_import.identifier("Order"), "order_value")
        self.assertEqual(extract_import.identifier("2024 Sales"), "c_2024_sales")
        self.assertEqual(
            extract_import.database_name("ENERGY - Power Grid Connections.twbx"),
            "wb_energy_power_grid_connections",
        )


@skipUnless(HYPER, "tableauhyperapi is not installed")
class ExtractImportTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.source = make_twbx(self.folder)

    def planned(self):
        with extract_import.opened_extracts(self.source) as get:
            planned = extract_import.plan(self.source, extract_import.describer(get))
            table = planned["tables"][0]
            return planned, list(extract_import.rows(get, table)), extract_import.counts(get, table)

    def test_plan_names_types_and_rows(self):
        planned, rows, counts = self.planned()
        self.assertEqual(planned["database"], "wb_grid_review")
        (table,) = planned["tables"]
        self.assertEqual(
            (table["schema"], table["table"], table["rows"]), ("extract_data", "power_grid", 2)
        )
        self.assertEqual(
            [(c["remote"], c["name"], c["pg_type"]) for c in table["columns"]],
            [
                ("Request ID", "request_id", "text"),
                ("Work Center", "work_center", "text"),
                ("Days to Complete", "days_to_complete", "bigint"),
                ("Is it done?", "is_it_done", "text"),
            ],
        )
        self.assertEqual(rows, [["R1", "North", "3", "Y"], ["R2", "South", None, "N"]])
        self.assertEqual(counts, [2, 2, 2, 1, 2])

    def test_rewritten_copy_reads_the_database_with_plain_names(self):
        planned, _, _ = self.planned()
        text = extract_import.workbook_member(self.source)[1]
        rewritten = extract_import.rewrite(text, planned, {"PGHOST_PORT": "54329"})
        copy = self.folder / "copy.twbx"
        extract_import.write_copy(
            self.source, planned["member"], rewritten, copy, {"Data/grid.hyper"}
        )
        with zipfile.ZipFile(copy) as archive:
            self.assertEqual(sorted(archive.namelist()), ["Grid Review.twb", "Image/logo.png"])
        workbook = normalize(parse_workbook(copy))
        (source,) = workbook.sources
        self.assertEqual(source.table, "extract_data.power_grid")
        self.assertEqual(source.connection, {"class": "postgres", "dbname": "wb_grid_review"})
        physical = {f.source_name: f.caption for f in workbook.fields if not f.formula}
        # Every column has a plain name; the original name stays as its caption,
        # an existing caption is kept, and the undeclared Work Center is added.
        self.assertEqual(
            physical,
            {
                "[request_id]": "Request ID",
                "[work_center]": "Work Center",
                "[days_to_complete]": "Days to Complete",
                "[is_it_done]": "Done?",
            },
        )
        formulas = {f.caption: f.formula for f in workbook.fields if f.formula}
        self.assertEqual(formulas["Average days"], "AVG([days_to_complete])")
        self.assertIn("[is_it_done]", formulas["Open share"])
        self.assertIn("[none:work_center:nk]", rewritten)
        self.assertIn("<remote-name>days_to_complete</remote-name>", rewritten)
        self.assertNotIn("class='hyper'", rewritten)


class ResolveMemberTests(TestCase):
    def test_finds_the_extract_tableau_recorded_elsewhere(self):
        names = ["Book.twb", "Data/Extracts/grid.hyper", "Data/Other/sales.hyper"]
        resolve = extract_import.resolve_member
        self.assertEqual(resolve(names, "Data/Extracts/grid.hyper"), "Data/Extracts/grid.hyper")
        self.assertEqual(
            resolve(names, "/var/folders/7k/T/tableau-temp/x/Data/Extracts/grid.hyper"),
            "Data/Extracts/grid.hyper",
        )
        self.assertEqual(
            resolve(names, "C:\\Users\\a\\Temp\\Data\\Other\\sales.hyper"),
            "Data/Other/sales.hyper",
        )
        with self.assertRaises(ValueError):
            resolve(names, "/tmp/missing.hyper")


@skipUnless(HYPER, "tableauhyperapi is not installed")
class ClassicExtractTests(TestCase):
    def test_the_copy_reads_one_table_in_place_of_the_original_source(self):
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            source = make_twbx(folder, CLASSIC, "Data/Extracts/grid.hyper")
            with extract_import.opened_extracts(source) as get:
                planned = extract_import.plan(source, extract_import.describer(get))
            (table,) = planned["tables"]
            self.assertEqual(
                (table["kind"], table["file"], table["rows"]),
                ("classic", "Data/Extracts/grid.hyper", 2),
            )
            text = extract_import.workbook_member(source)[1]
            rewritten = extract_import.rewrite(text, planned, {"PGHOST_PORT": "54329"})
            self.assertNotIn("excel-direct", rewritten)
            self.assertNotIn("<extract", rewritten)
            self.assertNotIn("Not extracted", rewritten)
            copy = folder / "copy.twbx"
            extract_import.write_copy(
                source, planned["member"], rewritten, copy, {"Data/Extracts/grid.hyper"}
            )
            workbook = normalize(parse_workbook(copy))
        (bound,) = workbook.sources
        self.assertEqual(bound.table, f"extract_data.{table['table']}")
        self.assertEqual(bound.connection, {"class": "postgres", "dbname": "wb_grid_review"})
        formulas = {f.caption: f.formula for f in workbook.fields if f.formula}
        self.assertEqual(formulas["Average days"], "AVG([days_to_complete])")


class ActivateTests(TestCase):
    def test_a_command_on_an_imported_database_switches_both_settings(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=False):
            root = Path(tmp)
            os.environ.pop("PGDATABASE", None)
            settings = {"PGDATABASE": "tab2strategy"}
            with patch.object(databases, "workbook_databases", return_value={"wb_grid"}):
                self.assertIsNone(databases.activate(root, "w.twbx", settings))
                databases.record(root, "wb_grid", datasource_id="D" * 32)
                self.assertEqual(databases.activate(root, "w.twbx", settings), "wb_grid")
                self.assertEqual(os.environ["PGDATABASE"], "wb_grid")
                self.assertEqual(os.environ["STRATEGY_WAREHOUSE_DATASOURCE_ID"], "D" * 32)
            self.assertEqual(databases.datasource_ids(root), {"D" * 32})
            with patch.object(databases, "workbook_databases", return_value={"tab2strategy"}):
                os.environ.pop("PGDATABASE")
                self.assertIsNone(databases.activate(root, "w.twbx", settings))
                self.assertNotIn("PGDATABASE", os.environ)

    def test_main_restores_the_settings_after_the_command(self):
        from tab2strategy.interfaces import control_cli

        with (
            patch.dict(os.environ, {"PGDATABASE": "before"}),
            patch.object(
                control_cli,
                "_main",
                side_effect=lambda *a: os.environ.update(PGDATABASE="wb_x") or 0,
            ),
        ):
            control_cli.main(["status"])
            self.assertEqual(os.environ["PGDATABASE"], "before")
