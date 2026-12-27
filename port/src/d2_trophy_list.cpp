#include "d2_trophy_list.h"
#include <algorithm>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <map>

namespace {
constexpr int KNOWN = 74, BASE = 56;   // trophies in Disgaea D2 and those before the add-ons, for a list without its TROPHY.TRP

uint64_t big(const uint8_t* p, int n) { uint64_t v = 0; for (int i = 0; i < n; i++) v = v << 8 | p[i]; return v; }

std::string read_all(const std::filesystem::path& path)
{
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) return {};
    const std::streamsize n = in.tellg();
    if (n <= 0) return {};
    std::string buf((size_t)n, '\0');
    in.seekg(0, std::ios::beg);
    in.read(buf.data(), n);
    buf.resize((size_t)in.gcount());
    return buf;
}

/* One text file out of the archive. */
std::string member(const std::string& trp, const char* wanted)
{
    if (trp.size() < 0x80) return {};
    const uint8_t* d = (const uint8_t*)trp.data();
    const uint64_t count = big(d + 0x10, 4), row = big(d + 0x14, 4);
    const uint64_t start = d[0x40] ? 0x40 : 0x60;   // the header grew in later versions of the format; D2 has the short one
    if (big(d, 4) != 0xDCA24D00 || count > 2000 || row < 0x40 || start + count * row > trp.size()) return {};
    for (uint64_t i = 0; i < count; i++) {
        const uint8_t* e = d + start + i * row;
        char name[33] = {};
        std::memcpy(name, e, 32);
        const uint64_t at = big(e + 0x20, 8), size = big(e + 0x28, 8);
        if (!std::strcmp(name, wanted) && at <= trp.size() && size <= trp.size() - at) return trp.substr((size_t)at, (size_t)size);
    }
    return {};
}

std::string between(const std::string& s, const char* open, const char* close)
{
    size_t a = s.find(open);
    if (a == std::string::npos) return {};
    a = s.find('>', a);
    if (a == std::string::npos) return {};
    const size_t b = s.find(close, a);
    if (b == std::string::npos) return {};
    std::string t = s.substr(a + 1, b - a - 1);
    static const char* const swap[][2] = {{"<![CDATA[", ""}, {"]]>", ""}, {"&lt;", "<"}, {"&gt;", ">"}, {"&quot;", "\""}, {"&apos;", "'"}, {"&#x0a;", "\n"}, {"&#x0A;", "\n"}, {"&#10;", "\n"}, {"&amp;", "&"}};
    for (auto& w : swap)
        for (size_t at = 0; (at = t.find(w[0], at)) != std::string::npos; at += std::strlen(w[1])) t.replace(at, std::strlen(w[0]), w[1]);
    for (char& c : t) if (c == '\r' || c == '\t') c = ' ';
    while (!t.empty() && (t.back() == '\n' || t.back() == ' ')) t.pop_back();
    return t;
}

std::string attribute(const std::string& tag, const char* name)
{
    const std::string key = std::string(" ") + name + "=\"";
    const size_t a = tag.find(key);
    if (a == std::string::npos) return {};
    const size_t b = tag.find('"', a + key.size());
    return b == std::string::npos ? std::string() : tag.substr(a + key.size(), b - a - key.size());
}
}

std::vector<D2TrophyEntry> d2_trophy_list_read(const std::string& path, const std::string& progress_dir)
{
    std::map<int, D2TrophyEntry> found;
    const std::string trp = path.empty() ? std::string() : read_all(std::filesystem::path(path));
    for (const char* file : {"TROP.SFM", "TROP_01.SFM", "TROPCONF.SFM"}) {
        const std::string xml = member(trp, file);
        for (size_t at = 0; (at = xml.find("<trophy ", at)) != std::string::npos; at += 8) {
            const size_t end = xml.find("</trophy>", at), close = xml.find('>', at);
            if (close == std::string::npos) break;
            const std::string tag = xml.substr(at, close - at), body = end == std::string::npos ? std::string() : xml.substr(close + 1, end - close - 1);
            const std::string id = attribute(tag, "id"), grade = attribute(tag, "ttype");
            if (id.empty()) continue;
            D2TrophyEntry& e = found[std::atoi(id.c_str())];
            if (!grade.empty()) e.grade = grade[0];
            if (attribute(tag, "hidden") == "yes") e.hidden = true;
            if (const std::string gid = attribute(tag, "gid"); !gid.empty()) e.group = std::atoi(gid.c_str());
            if (const std::string pid = attribute(tag, "pid"); !pid.empty()) e.platinum = std::atoi(pid.c_str());
            if (e.name.empty()) e.name = between(body, "<name", "</name>");
            if (e.detail.empty()) e.detail = between(body, "<detail", "</detail>");
        }
    }
    if (found.empty())
        for (int i = 0; i < KNOWN; i++) {
            found[i].grade = i ? 'B' : 'P';
            if (i > 0 && i < BASE) found[i].platinum = 0;
        }
    std::error_code error;
    for (std::filesystem::directory_iterator it(std::filesystem::path(progress_dir), error), last; !error && it != last; it.increment(error)) {
        if (it->path().extension() != ".json") continue;
        const std::string json = read_all(it->path());
        for (size_t at = 0; (at = json.find("\"id\":", at)) != std::string::npos; at += 5) {
            const auto e = found.find(std::atoi(json.c_str() + at + 5));
            if (e == found.end()) continue;
            e->second.earned = true;
            const size_t line = json.find('}', at), when = json.find("\"timestamp\":", at);
            if (when != std::string::npos && when < line) e->second.when = std::strtoull(json.c_str() + when + 12, nullptr, 10);
        }
    }
    std::vector<D2TrophyEntry> list;
    for (auto& e : found) { e.second.id = e.first; list.push_back(e.second); }
    return list;
}

int d2_trophy_platinum_due(const std::vector<D2TrophyEntry>& list, int now)
{
    for (const D2TrophyEntry& p : list) {
        if (p.grade != 'P' || p.earned) continue;
        int needed = 0;
        bool all = true;
        for (const D2TrophyEntry& e : list)
            if (e.platinum == p.id) { needed++; all = all && (e.earned || e.id == now); }
        if (needed && all) return p.id;
    }
    return -1;
}

int d2_trophy_percent(const std::vector<D2TrophyEntry>& list)
{
    long done = 0, all = 0;
    for (const D2TrophyEntry& e : list) {
        const int points = e.grade == 'P' ? 0 : e.grade == 'G' ? 90 : e.grade == 'S' ? 30 : 15;
        all += points;
        if (e.earned) done += points;
    }
    return all ? (int)(done * 100 / all) : 0;
}
