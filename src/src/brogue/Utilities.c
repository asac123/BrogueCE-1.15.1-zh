/*
 *  Utilities.c
 *  Brogue
 *
 *  Copyright 2012. All rights reserved.
 *
 *  This file is part of Brogue.
 *
 *  This program is free software: you can redistribute it and/or modify
 *  it under the terms of the GNU Affero General Public License as
 *  published by the Free Software Foundation, either version 3 of the
 *  License, or (at your option) any later version.
 *
 *  This program is distributed in the hope that it will be useful,
 *  but WITHOUT ANY WARRANTY; without even the implied warranty of
 *  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 *  GNU Affero General Public License for more details.
 *
 *  You should have received a copy of the GNU Affero General Public License
 *  along with this program.  If not, see <http://www.gnu.org/licenses/>.
 */

#include "Rogue.h"

// String Functions
boolean endswith(const char *str, const char *ending)
{
    int str_len = strlen(str), ending_len = strlen(ending);
    if (str_len < ending_len) return false;
    return strcmp(str + str_len - ending_len, ending) == 0 ? true : false;
}

void append(char *str, char *ending, int bufsize) {
    int str_len = strlen(str), ending_len = strlen(ending);
    if (str_len + ending_len + 1 > bufsize) return;
    strcpy(str + str_len, ending);
}

// UTF-8 / CJK display width support (i18n rendering, stage 4, scheme B).
// A byte < 0x80 behaves exactly as the old byte-at-a-time code did.

unsigned int utf8Decode(const char *s, int *bytesConsumed) {
    unsigned char c = (unsigned char) s[0];
    int len;
    unsigned int codepoint, minCodepoint;

    if (c < 0x80) {
        *bytesConsumed = 1;
        return c;
    }
    if ((c & 0xE0) == 0xC0) {
        len = 2; codepoint = c & 0x1F; minCodepoint = 0x80;
    } else if ((c & 0xF0) == 0xE0) {
        len = 3; codepoint = c & 0x0F; minCodepoint = 0x800;
    } else if ((c & 0xF8) == 0xF0) {
        len = 4; codepoint = c & 0x07; minCodepoint = 0x10000;
    } else {
        // Continuation byte or 0xF8+ lead byte: illegal, consume 1 byte.
        *bytesConsumed = 1;
        return 0xFFFD;
    }
    for (int i = 1; i < len; i++) {
        unsigned char cc = (unsigned char) s[i];
        if ((cc & 0xC0) != 0x80) {
            // Truncated sequence (including a NUL terminator): illegal.
            *bytesConsumed = 1;
            return 0xFFFD;
        }
        codepoint = (codepoint << 6) | (cc & 0x3F);
    }
    if (codepoint < minCodepoint || codepoint > 0x10FFFF
        || (codepoint >= 0xD800 && codepoint <= 0xDFFF)) {
        // Overlong encoding, out of range, or UTF-16 surrogate: illegal.
        *bytesConsumed = 1;
        return 0xFFFD;
    }
    *bytesConsumed = len;
    return codepoint;
}

short charDisplayWidth(unsigned int codepoint) {
    if (codepoint < 0x80) {
        return 1;
    }
    if (codepoint == 0x00A0) {
        return 1; // non-breaking space: same width as a space, never a break
    }
    // Fullwidth punctuation/symbols that CJK fonts render two cells wide.
    if (codepoint == 0x2013 || codepoint == 0x2014 // en/em dash
        || codepoint == 0x2018 || codepoint == 0x2019 // single quotes
        || codepoint == 0x201C || codepoint == 0x201D // double quotes
        || codepoint == 0x2026 // horizontal ellipsis
        || (codepoint >= 0x2190 && codepoint <= 0x2193)) { // arrows
        return 2;
    }
    if ((codepoint >= 0x1100 && codepoint <= 0x115F) // Hangul Jamo
        || (codepoint >= 0x2E80 && codepoint <= 0x303F) // CJK radicals, kana, ideographic symbols
        || (codepoint >= 0x3040 && codepoint <= 0xA4CF) // Hiragana, Katakana, Bopomofo, Hangul, CJK Unified
        || (codepoint >= 0xAC00 && codepoint <= 0xD7A3) // Hangul syllables
        || (codepoint >= 0xF900 && codepoint <= 0xFAFF) // CJK compatibility ideographs
        || (codepoint >= 0xFE30 && codepoint <= 0xFE4F) // CJK compatibility forms
        || (codepoint >= 0xFF00 && codepoint <= 0xFF60) // Fullwidth forms
        || (codepoint >= 0xFFE0 && codepoint <= 0xFFE6) // Fullwidth currency/signs
        || (codepoint >= 0x20000 && codepoint <= 0x3FFFD)) { // CJK Ext. B and later
        return 2;
    }
    return 1;
}

short strDisplayWidth(const char *str) {
    short width = 0;
    int i = 0, bytesConsumed;
    while (str[i]) {
        if (str[i] == COLOR_ESCAPE) {
            if (!str[i + 1] || !str[i + 2] || !str[i + 3]) {
                break; // truncated escape at end of string: stop here
            }
            i += 4; // color escapes take no cells
            continue;
        }
        width += charDisplayWidth(utf8Decode(&str[i], &bytesConsumed));
        i += bytesConsumed;
    }
    return width;
}

// CJK glyph slot table (i18n rendering, stage 4, scheme B).
// Slots are allocated on first use, in order of first appearance. The table
// is only a runtime mapping between code points and display-buffer glyph
// values; it is never saved (map cells never hold CJK glyphs), so the
// allocation order does not affect save files.
static unsigned int cjkSlotCodepoints[CJK_MAX_SLOTS];
static int cjkSlotCount = 0;

int cjkSlotForCodepoint(unsigned int codepoint) {
    for (int i = 0; i < cjkSlotCount; i++) {
        if (cjkSlotCodepoints[i] == codepoint) {
            return i;
        }
    }
    if (cjkSlotCount >= CJK_MAX_SLOTS) {
        return -1;
    }
    cjkSlotCodepoints[cjkSlotCount] = codepoint;
    return cjkSlotCount++;
}

unsigned int cjkCodepointForSlot(int slot) {
    if (slot < 0 || slot >= cjkSlotCount) {
        return 0;
    }
    return cjkSlotCodepoints[slot];
}

int cjkLeftGlyphForCodepoint(unsigned int codepoint) {
    int slot = cjkSlotForCodepoint(codepoint);
    if (slot < 0) {
        return 0;
    }
    return CJK_GLYPH_BASE + 2 * slot;
}

boolean cjkGlyphIsCjk(enum displayGlyph glyph) {
    return glyph >= CJK_GLYPH_BASE;
}

boolean cjkGlyphIsContinuation(enum displayGlyph glyph) {
    return glyph >= CJK_GLYPH_BASE && ((glyph - CJK_GLYPH_BASE) & 1);
}

unsigned int cjkCodepointForGlyph(enum displayGlyph glyph) {
    if (!cjkGlyphIsCjk(glyph)) {
        return 0;
    }
    return cjkCodepointForSlot((glyph - CJK_GLYPH_BASE) / 2);
}
