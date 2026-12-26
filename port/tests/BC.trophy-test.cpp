/* When the platinum is due (src/d2_trophy_list.cpp), without a TROPHY.TRP: trophies 1 to 55 count for number 0.
 * Build: c++ -std=c++20 BC.trophy-test.cpp ../src/d2_trophy_list.cpp */
#include "../src/d2_trophy_list.h"
#include <cstdio>
#include <filesystem>
#include <fstream>

int main()
{
    const auto dir = std::filesystem::temp_directory_path() / "d2-trophy-test";
    std::filesystem::remove_all(dir);
    std::filesystem::create_directories(dir);
    int failed = 0;
    auto earned = [&](int first, int last, int except = -1) {
        std::ofstream out(dir / "progress.json");
        out << "{\"trophies\":[";
        for (int i = first, n = 0; i <= last; i++)
            if (i != except) out << (n++ ? "," : "") << "{\"id\": " << i << ", \"timestamp\": 1}";
        out << "]}";
        out.close();
        return d2_trophy_list_read("", dir.string());
    };
    auto check = [&](const char* what, int got, int wanted) {
        if (got != wanted) { std::printf("%s: %d, not %d\n", what, got, wanted); failed++; }
    };
    check("all of them earned earlier", d2_trophy_platinum_due(earned(1, 55), -1), 0);
    check("add-ons too", d2_trophy_platinum_due(earned(1, 73), -1), 0);
    check("one missing", d2_trophy_platinum_due(earned(1, 55, 30), -1), -1);
    check("the missing one earned now", d2_trophy_platinum_due(earned(1, 55, 30), 30), 0);
    check("only the add-ons missing it", d2_trophy_platinum_due(earned(2, 73), -1), -1);
    check("platinum already there", d2_trophy_platinum_due(earned(0, 55), -1), -1);
    check("nothing earned", d2_trophy_platinum_due(earned(1, 0), -1), -1);
    std::filesystem::remove_all(dir);
    std::puts(failed ? "trophies FAILED" : "trophies ok");
    return failed != 0;
}
