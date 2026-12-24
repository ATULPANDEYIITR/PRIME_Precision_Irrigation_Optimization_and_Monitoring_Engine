#include "irrigation.hpp"
#include <cassert>
#include <cmath>
#include <iostream>
#include <stdexcept>

int main() {
    const IrrigationInput defaults{};
    const auto reference = calculate_recommendation(defaults);
    assert(reference.irrigate_now);
    assert(std::abs(reference.total_available_water_mm - 84.0) < 1e-9);
    assert(std::abs(reference.readily_available_water_mm - 42.0) < 1e-9);
    assert(reference.gross_volume_m3 > 0.0);

    IrrigationInput low_depletion{};
    low_depletion.current_depletion_pct = 10.0;
    const auto monitor = calculate_recommendation(low_depletion);
    assert(!monitor.irrigate_now);
    assert(monitor.gross_irrigation_mm == 0.0);
    assert(monitor.days_to_trigger > 0.0);

    IrrigationInput invalid{};
    invalid.area_ha = 0.0;
    bool rejected = false;
    try { (void)calculate_recommendation(invalid); }
    catch (const std::invalid_argument&) { rejected = true; }
    assert(rejected);

    std::cout << "PRIME C++ model tests passed.\n";
    return 0;
}
