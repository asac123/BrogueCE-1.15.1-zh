#ifndef __TILES_H__
#define __TILES_H__

#include <SDL.h>

void initTiles(void);
void resizeWindow(int width, int height);
void updateTile(int row, int column, short charIndex,
    short foreRed, short foreGreen, short foreBlue,
    short backRed, short backGreen, short backBlue);
void updateScreen(void);
SDL_Surface *captureScreen(void);

// CJK text (SDL_ttf, i18n rendering stage 4, scheme B). The SDL2 platform
// intercepts CJK glyphs in _plotChar and stores them here; updateScreen
// draws them in an extra pass after the tile passes.
void initCjkFont(void);
void shutdownCjkFont(void);
boolean cjkFontAvailable(void);
// Stores one CJK cell: left cells hold the code point, right (continuation)
// cells hold it with isContinuation set. codepoint 0 clears the cell.
void updateCjkTile(int row, int column, unsigned int codepoint, boolean isContinuation,
    short foreRed, short foreGreen, short foreBlue,
    short backRed, short backGreen, short backBlue);

#endif
