/* Mouse control for a game that only knows a pad.
 *
 * The game draws the pointing hand of every menu through few functions, so the port knows where the hand is on
 * screen (src/d2_native_options.cpp). With the mouse over another line of that menu, this presses up or down until
 * the hand is there; a click then confirms. Without a hand on screen the left button confirms (talking, examining)
 * or, held and dragged, is the left stick: it walks and moves the map cursor. Right button: cancel, or the camera
 * when dragged: a quarter turn (L1/R1) every now and then, as the game turns it. Wheel: up/down. Middle: triangle (menu). Side buttons: L1/R1.
 *
 * Coordinates are the game's own 1280x720. No Windows here: tests/BA.mouse-test.cpp runs it against a menu. */
#pragma once
#include <cstdint>
#include <cstdlib>

namespace d2mouse {

enum : uint32_t { UP = 1u << 4, DOWN = 1u << 6, L1 = 1u << 10, R1 = 1u << 11, TRIANGLE = 1u << 12, CIRCLE = 1u << 13, CROSS = 1u << 14 };
constexpr uint32_t kCentred = 0x80808080u;

struct Hand {
    bool seen;
    int x, y;
    int left = 0, top = 0, right = 0, bottom = 0;   // the window it is in; right 0 = not known
    void within(int bx, int by, int w, int h) { left = bx; top = by; right = bx + w; bottom = by + h; }
    bool outside(int px, int py) const { return right && (px < left || px > right || py < top || py > bottom); }
};
struct Output { uint32_t buttons, sticks; };

class Control {
public:
    void reset() { *this = Control(); }

    void move(int x, int y, uint64_t now)
    {
        if (std::abs(x - at_x) + std::abs(y - at_y) >= kNudge || !follow) { follow = true; tries = 0; last_dir = 0; }
        mx = x; my = y; moved = now;
        if (std::abs(x - at_x) + std::abs(y - at_y) >= kNudge) { at_x = x; at_y = y; }
        if (left_down && !left_drag && beyond(left_x, left_y) && !hand_at_press) left_drag = true;
        if (right_down && !right_drag && beyond(right_x, right_y)) { right_drag = true; turn_x = right_x; turned = false; }
        if (right_drag && !hand_at_right && std::abs(x - turn_x) >= (turned ? kTurnAgain : kTurn)) {
            push(x > turn_x ? L1 : R1);   // what is near follows the pointer
            turn_x = x; turned = true;
        }
    }

    /* True when the click was for the battle map: the caller asks the game which square it is. */
    bool left(bool down, int x, int y, bool hand, uint64_t now, bool map = false)
    {
        if (down) { left_down = true; left_drag = false; left_x = x; left_y = y; hand_at_press = hand; mx = x; my = y; return false; }
        const bool click = left_down && !left_drag;
        left_down = left_drag = false;
        if (!click) return false;
        if (!hand && map) return true;
        if (!hand) { push(CROSS); return false; }
        clicked = follow = true;   // confirm once the hand has reached the line under the pointer
        tries = 0; last_dir = 0; moved = now;
        return false;
    }

    void right(bool down, int x, int y, bool hand = false)
    {
        if (down) { right_down = true; hand_at_right = hand; right_drag = false; right_x = x; right_y = y; mx = x; my = y; return; }
        if (right_down && !right_drag) { clicked = false; push(CIRCLE); }
        right_down = right_drag = false;
    }

    void wheel(int notches)
    {
        follow = clicked = false;   // the hand now leads; the pointer takes over when it moves again
        for (int i = std::abs(notches); i > 0; i--) push(notches > 0 ? UP : DOWN);
    }

    void press(uint32_t button) { push(button); }

    Output tick(uint64_t now, Hand hand)
    {
        Output out = {0, kCentred};
        if (left_drag) out.sticks = (out.sticks & 0xFFFF0000u) | stick(left_x, left_y);
        const bool moved_on = phase == HOLD && last_dir && hand.seen && hand.y != before;   // the menu already took the press
        if (phase == HOLD && (now >= until || moved_on)) { phase = GAP; until = now + kGap; }
        if (phase == GAP && now >= until) phase = IDLE;
        if (phase == IDLE) {
            uint32_t next = 0;
            if (queued) { next = queue[0]; for (int i = 1; i < queued; i++) queue[i - 1] = queue[i]; queued--; }
            else next = steer(now, hand);
            if (next) { button = next; phase = HOLD; until = now + kHold; }
        }
        if (phase == HOLD) out.buttons = button;
        return out;
    }

private:
    enum Phase { IDLE, HOLD, GAP };
    static constexpr int kNudge = 6, kDrag = 14, kReach = 90, kTurn = 60, kTurnAgain = 220, kRowMiddle = 14, kLeftOfHand = 70, kRightOfHand = 640, kQueue = 6, kBeside = 40, kOver = 6, kLines = 70, kPicture = 120;
    static constexpr uint64_t kHold = 50, kGap = 30, kForget = 2500;

    /* The pointer is not on the menu the hand is in. In the list of characters the hand is on a portrait with a frame
     * of its own (84 x 84) in a line with another (396 x 62): neither is the menu. */
    bool away(const Hand& h) const
    {
        if (!h.right || h.right - h.left < kPicture) return mx < h.x - kLeftOfHand || mx > h.x + kRightOfHand;
        if (mx < h.left - kBeside || mx > h.right + kBeside) return true;
        return h.bottom - h.top >= kLines && (my < h.top - kOver || my > h.bottom + kOver);   // lower than two lines: a frame of one line, say nothing
    }
    bool beyond(int x, int y) const { return std::abs(mx - x) + std::abs(my - y) >= kDrag; }
    void push(uint32_t b) { if (queued < kQueue) queue[queued++] = b; }

    uint32_t stick(int x0, int y0) const
    {
        auto axis = [](int d) { d = d * 127 / kReach; return uint32_t(128 + (d < -127 ? -127 : d > 127 ? 127 : d)); };
        return axis(mx - x0) | axis(my - y0) << 8;
    }

    /* One step of the hand towards the pointer, or the confirmation that was waiting for it. */
    uint32_t steer(uint64_t now, Hand hand)
    {
        if (!hand.seen) { if (clicked) { clicked = false; return CROSS; } last_dir = 0; return 0; }
        if (!follow && !clicked) return 0;
        if (now - moved > kForget) { follow = clicked = false; return 0; }
        if (away(hand)) { clicked = false; last_dir = 0; return 0; }
        // another menu: how far apart its lines are is not known yet
        if (hand.x != menu.x || hand.left != menu.left || hand.top != menu.top || hand.right != menu.right) { row = last_dir = 0; menu = hand; }
        const int off = my - (hand.y + kRowMiddle);
        const int dir = off < 0 ? -1 : 1;
        if (last_dir) {
            const int went = hand.y - before;
            if (went == 0) { if (++tries >= 2) return stop(); }
            else if ((went < 0) != (last_dir < 0)) { const int back = -last_dir; stop(); return back < 0 ? UP : DOWN; }   // wrapped around the list: undo
            else { tries = 0; if (std::abs(went) < 120) row = std::abs(went); }
        }
        const int half = row ? row * 55 / 100 : 18;
        if (std::abs(off) <= (half < 12 ? 12 : half) || (last_dir && dir != last_dir && tries == 0)) {
            last_dir = 0; follow = false;
            if (clicked) { clicked = false; return CROSS; }
            return 0;
        }
        last_dir = dir; before = hand.y;
        return dir < 0 ? UP : DOWN;
    }
    uint32_t stop() { last_dir = 0; tries = 0; follow = clicked = false; return 0; }

    int mx = 0, my = 0, at_x = -9999, at_y = -9999;
    uint64_t moved = 0, until = 0;
    bool follow = false, clicked = false;
    bool left_down = false, left_drag = false, right_down = false, right_drag = false, hand_at_press = false, hand_at_right = false, turned = false;
    int left_x = 0, left_y = 0, right_x = 0, right_y = 0, turn_x = 0;
    int last_dir = 0, before = 0, tries = 0, row = 0;
    Hand menu = {false, 0, 0};
    uint32_t queue[kQueue] = {}, button = 0;
    int queued = 0;
    Phase phase = IDLE;
};

} // namespace d2mouse
