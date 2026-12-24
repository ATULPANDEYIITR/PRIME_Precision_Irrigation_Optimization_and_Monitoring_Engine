#include "cpp/irrigation.hpp"
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>

namespace {
void print_help() {
    std::cout
        << "PRIME irrigation calculator (C++17)\n"
        << "Usage: prime-cli [--area-ha N] [--eto N] [--kc N] [--root-depth N]\n"
        << "                [--awc N] [--mad N] [--depletion N] [--efficiency N]\n"
        << "                [--rain N]\n\n"
        << "Units: area ha; ET0 mm/day; root depth m; AWC mm/m; percentages 0-100; rain mm.\n";
}
double parse_number(const std::string& value, const std::string& name) {
    std::size_t consumed = 0;
    double parsed = 0.0;
    try { parsed = std::stod(value, &consumed); }
    catch (const std::exception&) { throw std::invalid_argument(name + " must be a number."); }
    if (consumed != value.size()) throw std::invalid_argument(name + " must be a number.");
    return parsed;
}
}

int main(int argc, char* argv[]) {
    try {
        IrrigationInput input;
        const std::map<std::string, double*> options{
            {"--area-ha", &input.area_ha}, {"--eto", &input.eto_mm_day},
            {"--kc", &input.crop_coefficient}, {"--root-depth", &input.root_depth_m},
            {"--awc", &input.available_water_mm_m}, {"--mad", &input.allowable_depletion_pct},
            {"--depletion", &input.current_depletion_pct}, {"--efficiency", &input.efficiency_pct},
            {"--rain", &input.effective_rain_mm},
        };
        for (int index = 1; index < argc; ++index) {
            const std::string argument(argv[index]);
            if (argument == "--help" || argument == "-h") { print_help(); return 0; }
            const auto found = options.find(argument);
            if (found == options.end()) throw std::invalid_argument("Unknown option: " + argument);
            if (index + 1 >= argc) throw std::invalid_argument("Missing value for " + argument);
            *found->second = parse_number(argv[++index], argument);
        }
        const IrrigationResult result = calculate_recommendation(input);
        std::cout << std::fixed << std::setprecision(1);
        std::cout << "PRIME | ROOT-ZONE WATER BALANCE\n";
        std::cout << "Decision: " << (result.irrigate_now ? "IRRIGATE NOW" : "CONTINUE MONITORING") << "\n";
        std::cout << "Crop ET: " << result.crop_et_mm_day << " mm/day\n";
        std::cout << "Total available water: " << result.total_available_water_mm << " mm\n";
        std::cout << "Management trigger: " << result.readily_available_water_mm << " mm\n";
        std::cout << "Projected depletion: " << result.projected_depletion_mm << " mm\n";
        std::cout << "Net refill: " << result.net_irrigation_mm << " mm\n";
        std::cout << "Gross application: " << result.gross_irrigation_mm << " mm\n";
        std::cout << "Gross field volume: " << result.gross_volume_m3 << " m3\n";
        if (result.days_to_trigger < 0.0) std::cout << "Estimated days to trigger: not projected (ETc is zero)\n";
        else std::cout << "Estimated days to trigger: " << result.days_to_trigger << "\n";
        std::cout << "Planning estimate only; verify field conditions before irrigation.\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "Error: " << error.what() << "\n";
        std::cerr << "Run prime-cli --help for usage.\n";
        return 2;
    }
}
