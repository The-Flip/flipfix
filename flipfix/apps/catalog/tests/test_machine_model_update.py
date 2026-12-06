"""Tests for machine model update view."""

from django.test import TestCase, tag
from django.urls import reverse

from flipfix.apps.catalog.models import MachineModel
from flipfix.apps.core.test_utils import (
    SuppressRequestLogsMixin,
    create_machine,
    create_maintainer_user,
    create_user,
)


@tag("views")
class MachineModelUpdateViewTests(SuppressRequestLogsMixin, TestCase):
    """Tests for MachineModelUpdateView (edit model details)."""

    def setUp(self):
        self.maintainer_user = create_maintainer_user()
        self.machine = create_machine()
        self.model = self.machine.model
        self.url = reverse("machine-model-edit", kwargs={"slug": self.model.slug})

    def test_requires_maintainer_access(self):
        """Non-maintainer users should not access the model edit page."""
        regular_user = create_user()
        self.client.force_login(regular_user)
        response = self.client.get(self.url)
        self.assertNotEqual(response.status_code, 200)

    def test_loads_for_maintainer(self):
        """Maintainer should see the model edit form."""
        self.client.force_login(self.maintainer_user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "catalog/machine_model_edit.html")

    def test_update_saves_changes(self):
        """Submitting the form should save model changes."""
        self.client.force_login(self.maintainer_user)
        response = self.client.post(
            self.url,
            {"name": "Updated Model Name", "manufacturer": "Bally"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.model.refresh_from_db()
        self.assertEqual(self.model.name, "Updated Model Name")
        self.assertEqual(self.model.manufacturer, "Bally")

    def test_powered_override_round_trips(self):
        """Each powered option saves: era default (None), powered, not powered."""
        self.client.force_login(self.maintainer_user)
        for submitted, expected in [("true", True), ("false", False), ("unknown", None)]:
            with self.subTest(submitted=submitted):
                response = self.client.post(
                    self.url, {"name": self.model.name, "powered": submitted}
                )
                self.assertEqual(response.status_code, 302)
                self.model.refresh_from_db()
                self.assertIs(self.model.powered, expected)

    def test_powered_default_choice_shows_era_default(self):
        """The "based on era" choice tells the editor what the default resolves to."""
        self.model.era = MachineModel.Era.PM
        self.model.save()
        self.client.force_login(self.maintainer_user)
        response = self.client.get(self.url)
        self.assertContains(response, "Based on era (not powered)")

    def test_powered_default_choice_follows_submitted_era_on_error(self):
        """A redisplayed invalid form shows the default for the era just submitted."""
        self.model.era = MachineModel.Era.SS
        self.model.save()
        self.client.force_login(self.maintainer_user)
        response = self.client.post(
            self.url, {"name": "", "era": MachineModel.Era.PM, "powered": "unknown"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Based on era (not powered)")

    def test_update_sets_updated_by(self):
        """Saving should set updated_by to the current user."""
        self.client.force_login(self.maintainer_user)
        self.client.post(self.url, {"name": "New Name"}, follow=True)
        self.model.refresh_from_db()
        self.assertEqual(self.model.updated_by, self.maintainer_user)

    def test_update_shows_success_message(self):
        """Saving should show a success message with the model name."""
        self.client.force_login(self.maintainer_user)
        response = self.client.post(self.url, {"name": "Star Trek"}, follow=True)
        msgs = list(response.context["messages"])
        self.assertEqual(len(msgs), 1)
        self.assertIn("Star Trek", str(msgs[0]))
        self.assertIn("saved", str(msgs[0]))

    def test_context_includes_instances(self):
        """Context should include instances of this model."""
        self.client.force_login(self.maintainer_user)
        response = self.client.get(self.url)
        self.assertIn("instances", response.context)
        self.assertIn(self.machine, response.context["instances"])

    def test_context_includes_machine_instance_for_breadcrumb(self):
        """Context should include first instance for breadcrumb navigation."""
        self.client.force_login(self.maintainer_user)
        response = self.client.get(self.url)
        self.assertEqual(response.context["machine_instance"], self.machine)
