#include "irrigation.hpp"
#include <algorithm>
#include <cmath>
#include <stdexcept>

void validate_input(const IrrigationInput& input) {
    const auto in_range = [](double value, double lower, double upper) {
        return std::isfinite(value) && value >= lower && value <= upper;
    };
    if (!in_range(input.area_ha, 0.01, 100000.0)) throw std::invalid_argument("area_ha must be between 0.01 and 100000.");
    if (!in_range(input.eto_mm_day, 0.0, 30.0)) throw std::invalid_argument("eto_mm_day must be between 0 and 30.");
    if (!in_range(input.crop_coefficient, 0.1, 2.5)) throw std::invalid_argument("crop_coefficient must be between 0.1 and 2.5.");
    if (!in_range(input.root_depth_m, 0.05, 3.0)) throw std::invalid_argument("root_depth_m must be between 0.05 and 3.");
    if (!in_range(input.available_water_mm_m, 20.0, 300.0)) throw std::invalid_argument("available_water_mm_m must be between 20 and 300.");
    if (!in_range(input.allowable_depletion_pct, 10.0, 80.0)) throw std::invalid_argument("allowable_depletion_pct must be between 10 and 80.");
    if (!in_range(input.current_depletion_pct, 0.0, 100.0)) throw std::invalid_argument("current_depletion_pct must be between 0 and 100.");
    if (!in_range(input.efficiency_pct, 30.0, 100.0)) throw std::invalid_argument("efficiency_pct must be between 30 and 100.");
    if (!in_range(input.effective_rain_mm, 0.0, 500.0)) throw std::invalid_argument("effective_rain_mm must be between 0 and 500.");
}

IrrigationResult calculate_recommendation(const IrrigationInput& input) {
    validate_input(input);
    IrrigationResult result;
    result.total_available_water_mm = input.available_water_mm_m * input.root_depth_m;
    result.readily_available_water_mm = result.total_available_water_mm * input.allowable_depletion_pct / 100.0;
    result.crop_et_mm_day = input.eto_mm_day * input.crop_coefficient;
    const double starting = result.total_available_water_mm * input.current_depletion_pct / 100.0;
    result.projected_depletion_mm = std::clamp(
        starting + result.crop_et_mm_day - input.effective_rain_mm, 0.0, result.total_available_water_mm
    );
    result.irrigate_now = result.projected_depletion_mm >= result.readily_available_water_mm - 1e-9;
    if (result.irrigate_now) {
        result.net_irrigation_mm = result.projected_depletion_mm;
        result.gross_irrigation_mm = result.net_irrigation_mm / (input.efficiency_pct / 100.0);
        result.gross_volume_m3 = result.gross_irrigation_mm * input.area_ha * 10.0;
        result.days_to_trigger = 0.0;
    } else if (result.crop_et_mm_day > 0.0) {
        result.days_to_trigger = (result.readily_available_water_mm - result.projected_depletion_mm) / result.crop_et_mm_day;
    }
    return result;
}
