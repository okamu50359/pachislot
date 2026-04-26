Put personal-use floor map images here.

The current images are Anaslo floor-map PNGs with seat numbers. The Android
view renders them in monochrome so prediction colors remain readable.

Expected filenames:

- island_akihabara.png
- espace_akihabara.png
- maruhan_toho_shinjuku.png
- big_apple_akihabara.png

Multi-floor stores can also use numbered images later. Add those filenames to
the payload's image_assets list when a store needs multiple separate maps.

Optional coordinate files:

- island_akihabara_seats.json
- espace_akihabara_seats.json
- maruhan_toho_shinjuku_seats.json
- big_apple_akihabara_seats.json

Coordinate JSON format:

{
  "seats": [
    { "seat_no": "4027", "x": 0.42, "y": 0.31, "w": 0.018, "h": 0.024 },
    { "seat_no": "4028", "x": 0.45, "y": 0.31, "w": 0.018, "h": 0.024 }
  ]
}

x, y, w, and h are normalized image coordinates from 0.0 to 1.0.
The app draws #1 gold, #2 silver, #3 bronze, and other predicted seats red.
