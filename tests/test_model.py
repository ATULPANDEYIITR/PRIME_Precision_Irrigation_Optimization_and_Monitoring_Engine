import unittest
from prime_engine.model import InputError, IrrigationInput, calculate_recommendation

VALID = {
    "area_ha": 2.4, "eto_mm_day": 5.2, "crop_coefficient": 1.15,
    "root_depth_m": 0.6, "available_water_mm_m": 140,
    "allowable_depletion_pct": 50, "current_depletion_pct": 54,
    "efficiency_pct": 85, "effective_rain_mm": 0,
}


class IrrigationModelTests(unittest.TestCase):
    def calculate(self, **overrides):
        return calculate_recommendation(IrrigationInput.from_payload({**VALID, **overrides}))

    def test_reference_scenario_recommends_irrigation(self):
        result = self.calculate()
        self.assertEqual(result.status, "irrigate_now")
        self.assertAlmostEqual(result.total_available_water_mm, 84.0)
        self.assertAlmostEqual(result.readily_available_water_mm, 42.0)
        self.assertGreater(result.gross_volume_m3, 0)

    def test_low_depletion_recommends_monitoring(self):
        result = self.calculate(current_depletion_pct=10)
        self.assertEqual(result.status, "monitor")
        self.assertEqual(result.gross_irrigation_mm, 0)
        self.assertGreater(result.days_to_trigger, 0)

    def test_effective_rain_reduces_projected_depletion(self):
        dry = self.calculate(effective_rain_mm=0)
        wet = self.calculate(effective_rain_mm=12)
        self.assertLess(wet.projected_depletion_mm, dry.projected_depletion_mm)

    def test_efficiency_changes_gross_not_net_depth(self):
        efficient = self.calculate(efficiency_pct=95)
        less_efficient = self.calculate(efficiency_pct=70)
        self.assertAlmostEqual(efficient.net_irrigation_mm, less_efficient.net_irrigation_mm)
        self.assertGreater(less_efficient.gross_irrigation_mm, efficient.gross_irrigation_mm)

    def test_volume_scales_with_area(self):
        one = self.calculate(area_ha=1)
        two = self.calculate(area_ha=2)
        self.assertAlmostEqual(two.gross_volume_m3, one.gross_volume_m3 * 2)

    def test_invalid_ranges_are_rejected(self):
        for field, value in (("area_ha", 0), ("efficiency_pct", 0), ("root_depth_m", 4)):
            with self.subTest(field=field), self.assertRaises(InputError):
                self.calculate(**{field: value})

    def test_non_finite_values_are_rejected(self):
        with self.assertRaises(InputError):
            self.calculate(eto_mm_day=float("nan"))

    def test_missing_and_unknown_fields_are_rejected(self):
        incomplete = dict(VALID)
        del incomplete["area_ha"]
        with self.assertRaises(InputError):
            IrrigationInput.from_payload(incomplete)
        with self.assertRaises(InputError):
            IrrigationInput.from_payload({**VALID, "unexpected": 1})

    def test_boolean_is_not_accepted_as_a_number(self):
        with self.assertRaises(InputError):
            self.calculate(area_ha=True)

    def test_zero_et_has_no_fabricated_days_to_trigger(self):
        result = self.calculate(eto_mm_day=0, current_depletion_pct=0)
        self.assertIsNone(result.days_to_trigger)


if __name__ == "__main__":
    unittest.main()
