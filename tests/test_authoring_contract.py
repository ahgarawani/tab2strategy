import copy
import json
from pathlib import Path
import unittest
from stc_migration.domain.strategy_authoring_contract import verify_template_structure


class TemplateContractTests(unittest.TestCase):
    def setUp(self):
        self.definition = json.loads(
            (Path(__file__).parent / "fixtures/strategy_two_bars_definition.json").read_text()
        )
        self.ids = [d["id"] for d in self.definition["datasets"]]

    def test_clone_is_not_proof_of_new_authoring_or_field_rebinding(self):
        evidence = verify_template_structure(
            self.definition, copy.deepcopy(self.definition), self.ids
        )
        self.assertTrue(evidence["chart_structure_preserved"])
        self.assertFalse(evidence["de_novo_authoring_verified"])
        self.assertFalse(evidence["field_rebinding_verified"])

    def test_old_dataset_must_not_pass_as_rebound_template(self):
        with self.assertRaises(ValueError):
            verify_template_structure(self.definition, self.definition, ["F" * 32])

    def test_missing_chart_is_not_success(self):
        target = copy.deepcopy(self.definition)
        target["chapters"][0]["pages"][0]["visualizations"].pop()
        with self.assertRaises(ValueError):
            verify_template_structure(self.definition, target, self.ids)
