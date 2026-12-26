/* The trophy list for the page inside the game: names, descriptions and grades from the player's own TROPHY.TRP
 * (D2_TROPHY_TRP, set by the launcher) and what was earned from the file the runtime writes. Nothing is shipped. */
#pragma once
#include <cstdint>
#include <string>
#include <vector>

struct D2TrophyEntry {
    int id = 0;
    char grade = 'B';                 // P, G, S or B
    bool hidden = false, earned = false;
    uint64_t when = 0;                // as the runtime stored it; 0 when unknown
    std::string name, detail;
};

/* Reads both files again; without a TROPHY.TRP the entries have no names. */
std::vector<D2TrophyEntry> d2_trophy_list_read(const std::string& trp, const std::string& progress_dir);
/* 0..100 weighted by grade like the console does (15/30/90, the platinum does not count). */
int d2_trophy_percent(const std::vector<D2TrophyEntry>& list);
