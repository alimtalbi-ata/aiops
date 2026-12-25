"""Focused offline checks for the optional, read-only ONTAP timeline page."""
import pathlib
import unittest

PAGE = pathlib.Path(__file__).with_name("observed_source_timeline.html")


class TimelinePageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = PAGE.read_text(encoding="utf-8")

    def test_explicit_three_phase_timeline_and_contract(self):
        for marker in ('"BASELINE","DEGRADED","RESTORED"',
                       'aiops.demo.observed-source-presentation.v1',
                       'SOURCE_BYTES_VERIFIED_ONLY',
                       'source_packet_bytes_verified',
                       'full_provenance_envelope_verified',
                       'diagnostic_ai_qualified',
                       'canonical_incident_admitted',
                       'action_executed',
                       'gamma_readback_qualified',
                       'production_authorized'):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.page)

    def test_offline_read_only_and_dom_text_safety(self):
        self.assertIn('type="file"', self.page)
        self.assertIn('textContent=value', self.page)
        self.assertNotIn('innerHTML', self.page)
        self.assertNotIn('fetch(', self.page)
        self.assertNotIn('XMLHttpRequest', self.page)
        self.assertNotIn('localStorage', self.page)
        self.assertNotIn('sessionStorage', self.page)
        self.assertNotIn('Authorization:', self.page)
        self.assertNotIn('bearer_token', self.page)
        self.assertIn('file.size>262144', self.page)

    def test_local_json_never_claims_browser_authenticated_provenance(self):
        self.assertIn("Le navigateur vérifie seulement la structure du fichier", self.page)
        self.assertIn("non vérifiée par le navigateur", self.page)
        self.assertIn("Déclaré par le reçu — non authentifié ici", self.page)

    def test_synthetic_fixture_is_visibly_disclosed(self):
        fixture = pathlib.Path(__file__).with_name("make_synthetic_timeline_fixture.py").read_text(encoding="utf-8")
        self.assertIn('"synthetic_ui_fixture": True', fixture)
        self.assertIn("DONNÉES SYNTHÉTIQUES", self.page)
        self.assertIn('$("fixture-warning").hidden=x.synthetic_ui_fixture!==true', self.page)
        self.assertIn("x.synthetic_ui_fixture!==true", self.page)

    def test_operator_scenario_is_readable_without_invented_ai_or_remediation(self):
        for marker in ('id="summary"', 'phaseLabels={BASELINE:',
                       'Dégradation observée', 'État restauré déclaré',
                       'Diagnostic IA qualifié', 'Action exécutée',
                       'box.dataset.phase=o.phase',
                       '$("summary").replaceChildren()'):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.page)

    def test_interactive_walkthrough_is_read_only_and_resets_on_new_receipt(self):
        for marker in ('id="phase-focus"', 'phaseNarratives={BASELINE:',
                       'Examiner cette phase', 'aria-current',
                       'describePhase(o.phase)',
                       '$("phase-focus").textContent="Choisir une phase'):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.page)

    def test_source_comparison_does_not_claim_business_impact(self):
        for marker in ('id="source-comparison"', 'distinctDigests.size',
                       'empreinte différente', 'empreinte identique',
                       'contenu source non interprété',
                       '$("source-comparison").replaceChildren()'):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.page)

    def test_simulator_symptom_panel_requires_matching_source_run(self):
        for marker in ('id="symptoms-file"', 'id="symptoms-status"',
                       'validSymptoms(x,currentPresentation)',
                       'o.external_id.startsWith(x.sim_run_id+":")',
                       'o.active_paths===[2,1,2][i]',
                       'resetSymptoms();$("content").hidden=true',
                       'Télémétrie synthétique rapprochée par identifiant'):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.page)

    def test_stale_symptoms_are_ignored_after_receipt_change(self):
        for marker in ("let loadGeneration=0;", "const generation=loadGeneration;",
                       "if(generation!==loadGeneration)return;",
                       "++loadGeneration;const generation=loadGeneration;resetSymptoms();"):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.page)

    def test_stale_receipt_and_bundle_completions_are_rejected(self):
        for marker in ("++loadGeneration;const generation=loadGeneration;resetSymptoms();",
                       "if(generation!==loadGeneration)return;if(!valid(x))",
                       "const receiptGeneration=loadGeneration;",
                       "if(receiptGeneration!==loadGeneration)return;"):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.page)

    def test_stale_bundle_failure_does_not_clear_new_session(self):
        self.assertIn("let ownedGeneration=generation;", self.page)
        self.assertIn("ownedGeneration=receiptGeneration;", self.page)
        self.assertIn("if(ownedGeneration===loadGeneration){resetSymptoms();", self.page)
        self.assertNotIn("generation+1===loadGeneration", self.page)

    def test_refuses_partial_or_ambiguous_receipts(self):
        self.assertIn('x.matched_count!==3', self.page)
        self.assertIn('x.write_attempts!==0', self.page)
        self.assertIn('p.observations.length!==3', self.page)
        self.assertIn('ids.has(o.external_id)', self.page)
        self.assertIn('p[k]!==false', self.page)


if __name__ == "__main__":
    unittest.main()
