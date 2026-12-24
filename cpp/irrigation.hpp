#pragma once

struct IrrigationInput {
    double area_ha = 2.4;
    double eto_mm_day = 5.2;
    double crop_coefficient = 1.15;
    double root_depth_m = 0.6;
    double available_water_mm_m = 140.0;
    double allowable_depletion_pct = 50.0;
    double current_depletion_pct = 54.0;
    double efficiency_pct = 85.0;
    double effective_rain_mm = 0.0;
};

struct IrrigationResult {
    bool irrigate_now = false;
    double crop_et_mm_day = 0.0;
    double total_available_water_mm = 0.0;
    double readily_available_water_mm = 0.0;
    double projected_depletion_mm = 0.0;
    double net_irrigation_mm = 0.0;
    double gross_irrigation_mm = 0.0;
    double gross_volume_m3 = 0.0;
    double days_to_trigger = -1.0;
};

IrrigationResult calculate_recommendation(const IrrigationInput& input);
void validate_input(const IrrigationInput& input);
