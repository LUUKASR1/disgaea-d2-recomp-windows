/* Mouse control (d2_mouse.h) against a menu that behaves like the game's: one step per press, wrapping at the ends,
 * and the hand drawn a couple of frames later. Build: c++ -std=c++17 -I.. BA.mouse-test.cpp */
#include "../d2_mouse.h"
#include <cstdio>
#include <vector>
using namespace d2mouse;

struct Menu {
    int rows, row, top, step, x; bool open = true;
    int turns = 0; uint32_t last = 0; int confirms = 0, cancels = 0, moves = 0, confirmed_row = -1;
    std::vector<int> shown;   // what was drawn in the last frames
    void frame(uint32_t buttons)
    {
        const uint32_t down = buttons & ~last; last = buttons;
        if (down & UP) { row = (row + rows - 1) % rows; moves++; }
        if (down & DOWN) { row = (row + 1) % rows; moves++; }
        if (down & CROSS) { confirms++; confirmed_row = row; }
        if (down & CIRCLE) cancels++;
        if (down & L1) turns--;
        if (down & R1) turns++;
        shown.push_back(top + row * step);
        if (shown.size() > 3) shown.erase(shown.begin());
    }
    Hand hand() const { return Hand{open && !shown.empty(), x, shown.empty() ? 0 : shown.front()}; }
};
static int failed = 0;
#define CHECK(c) do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); failed++; } } while (0)

int main()
{
    for (int ms : {16, 33}) for (int step : {24, 32, 46}) for (int from = 0; from < 12; from++) for (int to = 0; to < 12; to++) {
        Menu m{12, from, 103, step, 100}; Control c; uint64_t now = 1000; Output o{};
        auto run = [&](int time) { for (int t = 0; t < time; t += ms) { now += ms; o = c.tick(now, m.hand()); m.frame(o.buttons); } };
        run(100);
        c.move(300, 103 + to * step + 14, now); run(2400);
        CHECK(m.row == to); CHECK(m.confirms == 0);
        const int moves = m.moves;
        c.left(true, 300, 103 + to * step + 14, true, now); c.left(false, 300, 103 + to * step + 14, true, now); run(400);
        CHECK(m.confirms == 1 && m.confirmed_row == to && m.moves == moves);
        // a click straight on another line goes there first
        const int other = (to + 5) % 12;
        c.left(true, 300, 103 + other * step + 14, true, now); c.left(false, 300, 103 + other * step + 14, true, now); run(2400);
        CHECK(m.confirms == 2 && m.confirmed_row == other);
    }
    {   // pointer below the list: the hand must not run in circles, and a click there confirms nothing
        Menu m{4, 0, 103, 32, 100}; Control c; uint64_t now = 1000;
        auto run = [&](int time) { for (int t = 0; t < time; t += 16) { now += 16; m.frame(c.tick(now, m.hand()).buttons); } };
        run(100); c.move(300, 600, now); run(2400);
        CHECK(m.row == 3); CHECK(m.moves <= 6);
        c.left(true, 300, 600, true, now); c.left(false, 300, 600, true, now); run(1500);
        CHECK(m.confirms == 0 && m.row == 3);
        c.right(true, 300, 600); c.right(false, 300, 600); run(300); CHECK(m.cancels == 1);
        c.wheel(2); run(500); CHECK(m.row == 1);
    }
    {   // the window is known: its whole width counts, however far from the hand, and nothing outside it does
        Menu m{7, 0, 103, 32, 100}; Control c; uint64_t now = 1000;
        auto hand = [&] { Hand h = m.hand(); h.within(90, 96, 720, 240); return h; };
        auto run = [&](int time) { for (int t = 0; t < time; t += 16) { now += 16; m.frame(c.tick(now, hand()).buttons); } };
        auto click = [&](int x, int y) { c.move(x, y, now); c.left(true, x, y, true, now); c.left(false, x, y, true, now); run(2400); };
        run(100);
        click(782, 103 + 3 * 32 + 14); CHECK(m.confirms == 1 && m.confirmed_row == 3);   // the arrow at the right end of a value
        const int moves = m.moves;
        click(400, 40); click(400, 500); click(900, 210); CHECK(m.confirms == 1 && m.moves == moves);
        c.move(400, 103 + 14, now); run(2400); CHECK(m.row == 0 && m.confirms == 1);
    }
    {   // from a menu with tall lines to a question with short ones: "yes" is another line, not the one the hand is on
        Menu tall{5, 0, 98, 60, 1040}; Control c; uint64_t now = 1000;
        for (int t = 0; t < 100; t += 16) { now += 16; tall.frame(c.tick(now, tall.hand()).buttons); }
        c.move(1080, 98 + 3 * 60 + 14, now);
        for (int t = 0; t < 2400; t += 16) { now += 16; tall.frame(c.tick(now, tall.hand()).buttons); }
        CHECK(tall.row == 3);
        Menu ask{2, 1, 285, 34, 607};
        auto run = [&](int time) { for (int t = 0; t < time; t += 16) { now += 16; Hand h = ask.hand(); h.within(538, 210, 204, 150); ask.frame(c.tick(now, h).buttons); } };
        run(100); c.move(633, 306, now); run(1500); CHECK(ask.row == 0 && ask.confirms == 0);
        c.left(true, 633, 306, true, now); c.left(false, 633, 306, true, now); run(500); CHECK(ask.confirms == 1 && ask.confirmed_row == 0);
    }
    for (int narrow = 0; narrow < 2; narrow++) {   // the list of characters: the only window known is the portrait's, or the line's
        Menu m{5, 0, 72, 68, 60}; Control c; uint64_t now = 1000;
        auto hand = [&] { Hand h = m.hand(); if (narrow) h.within(80, h.y - 25, 84, 84); else h.within(90, h.y - 21, 396, 62); return h; };
        auto run = [&](int time) { for (int t = 0; t < time; t += 16) { now += 16; m.frame(c.tick(now, hand()).buttons); } };
        run(100);
        for (int to : {1, 4, 2, 0}) {
            const int y = 72 + to * 68 + 14, n = m.confirms;
            c.move(300, y, now); run(2400); CHECK(m.row == to && m.confirms == n);
            c.left(true, 300, y, true, now); c.left(false, 300, y, true, now); run(500); CHECK(m.confirms == n + 1 && m.confirmed_row == to);
        }
    }
    {   // no menu: click confirms, drag is the stick and not a click
        Menu m{1, 0, 0, 1, 0}; m.open = false; Control c; uint64_t now = 1000; Output o{};
        auto run = [&](int time) { for (int t = 0; t < time; t += 16) { now += 16; o = c.tick(now, m.hand()); m.frame(o.buttons); } };
        c.left(true, 640, 360, false, now); c.left(false, 640, 360, false, now); run(300); CHECK(m.confirms == 1);
        c.left(true, 640, 360, false, now); c.move(740, 360, now); run(50);
        CHECK((o.sticks & 0xFF) == 255 && ((o.sticks >> 8) & 0xFF) == 128 && (o.sticks >> 16) == 0x8080);
        c.left(false, 740, 360, false, now); run(300); CHECK(o.sticks == kCentred && m.confirms == 1);
        m.turns = 0;
        c.right(true, 640, 360);
        for (int x = 640; x <= 760; x += 10) { c.move(x, 360, now); run(16); }
        c.right(false, 760, 360); run(300);
        CHECK(m.turns == -1 && m.cancels == 0 && o.sticks == kCentred);   // one quarter turn, and no "back"
        c.right(true, 640, 360);
        for (int x = 640; x >= 300; x -= 10) { c.move(x, 360, now); run(16); }
        c.right(false, 300, 360); run(300); CHECK(m.turns == 1);          // two the other way
    }
    {   // a list of targets beside the map: a click on the map is handed over, one on the list confirms its line
        Menu m{6, 0, 103, 34, 754}; Control c; uint64_t now = 1000;
        auto hand = [&] { Hand h = m.hand(); h.within(744, 100, 446, 218); return h; };
        auto run = [&](int time) { for (int t = 0; t < time; t += 16) { now += 16; m.frame(c.tick(now, hand()).buttons); } };
        auto click = [&](int x, int y) {
            c.move(x, y, now); c.left(true, x, y, hand().seen, now);
            const bool target = hand().outside(x, y), map = c.left(false, x, y, hand().seen && !target, now, target);
            run(2400); return map;
        };
        run(100);
        CHECK(click(400, 300)); CHECK(m.moves == 0 && m.confirms == 0);
        CHECK(!click(900, 103 + 3 * 34 + 14)); CHECK(m.confirms == 1 && m.confirmed_row == 3);
        CHECK(!m.hand().outside(400, 300));   // no window known: never the map
    }
    std::printf(failed ? "%d failures\n" : "mouse ok\n", failed);
    return failed != 0;
}
