"""The symbols of the town map: for district types and business types
(chosen in the rules editor) and for the owner's own markers.

Each is one path on a 10 x 10 grid, filled by the even-odd rule, so the page
(templatetags/map_symbols.py), the map's SVG (world/townmap.py) and the
picture made in the browser (static/js/town_map.js) can all draw it. The
name is what the map's legend calls everything that has the symbol: general
enough for all the kinds of business that share it.
"""
from django.utils.translation import gettext_lazy as _

INK = "#4a3b2c"

SYMBOLS = {
    # Government, faith, defence.
    "castle": (_("Castle"), "M1 9V3h1.5v1.5H4V3h2v1.5h1.5V3H9v6Z"),
    "townhall": (_("Public offices"), "M4.7 0h.5L7 .7l-1.8.7v.8L9 4.5v.7H1v-.7l3.7-2.3ZM1.6 5.7h1.2v2.6H1.6ZM4.4 "
                 "5.7h1.2v2.6H4.4ZM7.2 5.7h1.2v2.6H7.2ZM1 8.6h8v.8H1Z"),
    "scales": (_("Law"), "M4.6 1h.8v1h3l1.2 3.4a1.5 1.5 0 0 1-3 0l1.1-2.6H5.4V8H7v1H3V8h1.6V2.8H2.3l1.1 2.6a1.5 "
               "1.5 0 0 1-3 0L1.6 2h3Z"),
    "prison": (_("Prisons"), "M1.5 1h7v8h-7ZM2.5 2v6h.9V2ZM4.5 2v6h1V2ZM6.6 2v6h.9V2Z"),
    "garrison": (_("Guard and garrison"), "M5 1 9 2.5V5c0 2.4-1.7 3.7-4 4.5C2.7 8.7 1 7.4 1 5V2.5Z"),
    "tower": (_("Tower"), "M2.5.8h1.2v1h.7v-1h1.2v1h.7v-1h1.2v2.6L6.9 4v4.4h.9v.9H2.2v-.9h.9V4l-.6-.6ZM4.5 "
              "5h1v1.6h-1Z"),
    "temple": (_("Temples"), "M5 1 9 4H1Zm-3 4h1.2v3.5H2Zm2.4 0h1.2v3.5H4.4Zm2.4 0H8v3.5H6.8ZM1 9h8v.8H1Z"),
    "candle": (_("Shrines and chapels"), "M3.5 4.5h3V8h-3ZM2 8.3h6v.9H2ZM5 .8c.9 1 1.2 1.6 1.2 2.1a1.2 1.2 0 0 "
               "1-2.4 0C3.8 2.4 4.1 1.8 5 .8Z"),
    "grave": (_("Undertakers and graves"), "M2.5 8.7V4a2.5 2.5 0 0 1 5 0v4.7ZM4.6 3.3v1h-1v.8h1v2h.8v-2h1v-.8h-1v-1Z"
              "M1 9h8v.6H1Z"),
    "banner": (_("Guild halls"), "M2 .8h6v7.9L5 7 2 8.7ZM5 2.2l-.6 1.3-1.4.2 1 1-.2 1.4L5 5.4l1.2.7L6 4.7l1-1-1.4"
               "-.2Z"),
    # Trade and crafts.
    "market": (_("Market"), "M1 3.5 2 1h6l1 2.5Zm0 .8h8V5H1Zm1 1.4h1.2V9H2Zm4.8 0H8V9H6.8ZM1 9h8v.8H1Z"),
    "bag": (_("Shops and traders"), "M3 3.2C3 1.9 3.8 1 5 1s2 .9 2 2.2h1.4L9 9H1l.6-5.8ZM3.9 3.2h2.2C6.1 2.4 5.7 "
            "1.9 5 1.9s-1.1.5-1.1 1.3Z"),
    "coin": (_("Money"), "M5 1a4 4 0 1 0 0 8 4 4 0 1 0 0-8ZM5 2a3 3 0 1 1 0 6 3 3 0 1 1 0-6ZM4.5 3.2h1v3.6h-1Z"),
    "crate": (_("Warehouses"), "M1 1.5h8v7H1ZM2 2.5v3.7l4.4-3.7ZM8 2.7 2.7 7.5H8Z"),
    "mug": (_("Taverns and drink"), "M1.5 3h5v6h-5ZM6.5 4H8a1 1 0 0 1 1 1v2a1 1 0 0 1-1 1H6.5V7H8V5H6.5ZM1.3 2.6a1 "
            "1 0 0 1 1.2-1.2 1.3 1.3 0 0 1 2.6 0 1 1 0 0 1 1.6 1.2Z"),
    "bed": (_("Inns and lodging"), "M.8 2.5h1v3h7.4v3h-1v-1H1.8v1h-1ZM2.3 3.6h2V5h-2ZM4.8 3.8h3.4a1 1 0 0 1 1 "
            "1V5H4.8Z"),
    "bread": (_("Food"), "M1 5.5C1 3.6 3 2.7 5 2.7s4 .9 4 2.8c0 .7-.4 1-.8 1.1V8H1.8V6.6C1.4 6.5 1 6.2 1 5.5ZM3 "
              "3.8 4 5.4l.5-.3-1-1.6ZM5 3.6l1 1.6.5-.3-1-1.6Z"),
    "fish": (_("Fish"), "M.8 5C2 3.2 3.6 2.6 5 2.6s2 .9 2.6 1.8l1.8-1.5v4.2L7.6 5.6C7 6.5 6.4 7.4 5 7.4S2 6.8.8 "
             "5ZM2.6 4.5a.4.4 0 1 0 .8 0 .4.4 0 1 0-.8 0Z"),
    "wheat": (_("Farming and grain"), "M4.7 9.3V3.9h.6v5.4ZM5 .5c.8.8.8 1.7 0 2.5-.8-.8-.8-1.7 0-2.5ZM4.5 5C3.2 4.9 "
              "2.6 4.2 2.6 3c1.2.1 1.9.8 1.9 2ZM5.5 5c1.3-.1 1.9-.8 1.9-2-1.2.1-1.9.8-1.9 2ZM4.5 7.4c-1.3-.1-1.9-.8"
              "-1.9-2 1.2.1 1.9.8 1.9 2ZM5.5 7.4c1.3-.1 1.9-.8 1.9-2-1.2.1-1.9.8-1.9 2Z"),
    "mill": (_("Mills"), "M5 3 7.3.7l.6.6L5.6 3.6l2.3 2.3-.6.6L5 4.2 2.7 6.5l-.6-.6 2.3-2.3-2.3-2.3.6-.6ZM4.1 "
             "5.8 5 4.9l.9.9.9 3.5H3.2Z"),
    "shirt": (_("Clothes and cloth"), "M3.5 1.5 1 3l.9 2L3 4.5v4.2h4V4.5L8.1 5 9 3 6.5 1.5C6 2.4 4 2.4 3.5 1.5Z"),
    "hammer": (_("Builders and woodworkers"), "M2.2 2h4.6c1 0 1.7.6 2 1.4H6.1v1.1h-.6V9H4.3V4.5H2.2Z"),
    "anvil": (_("Smiths"), "M1 3h1.8v-.5H9v1C7.6 3.6 6.6 4.4 6.4 5.5c0 .8.6 1.2 1.3 1.5v1.2H2.8V7C3.5 6.7 4 6.2 4 "
              "5.5H3C1.8 5.5 1 4.5 1 3Z"),
    "swords": (_("Arms and armour"), "M1 1h1.3L5 3.9 7.7 1H9v1.3L6.1 5l1.8 1.8.7-.7.6.6-1 1 1 1-.5.5-1-1-1 1-.6-.6"
               ".7-.7L5 6.1 3.2 7.9l.7.7-.6.6-1-1-1 1-.5-.5 1-1-1-1 .6-.6.7.7L3.9 5 1 2.3Z"),
    "gem": (_("Jewels and luxuries"), "M2.8 1.8h4.4L9.3 4 5 9 .7 4ZM2.6 4 5 7.2 7.4 4Z"),
    "pick": (_("Mines and quarries"), "M1 3.8C2.8 1.6 7.2 1.6 9 3.8 7.9 3.3 6.7 3 5.6 3v6.2H4.4V3C3.3 3 2.1 3.3 1 "
             "3.8Z"),
    "horseshoe": (_("Stables and carriages"), "M2 9V8h.6C1.6 6.7 1 5.5 1 4.3a4 4 0 0 1 8 0C9 5.5 8.4 6.7 7.4 8H8v1"
                  "H5.9V8C7 6.7 7.5 5.4 7.5 4.3a2.5 2.5 0 0 0-5 0C2.5 5.4 3 6.7 4.1 8v1Z"),
    "anchor": (_("Harbour"), "M4.4 1.5a.6.6 0 1 1 1.2 0V3H7v1H5.6v4.1C7 7.9 8 7 8.2 5.8h-.8l1.3-1.4L10 5.8h-.8C9 7.8 "
               "7.2 9.2 5 9.2S1 7.8.8 5.8H0l1.3-1.4 1.3 1.4h-.8C2 7 3 7.9 4.4 8.1V4H3V3h1.4Z"),
    "ship": (_("Ships and boats"), "M1 6.5h8L7.9 9H2.1ZM4.5 1v5H1.8ZM5.2 1.5l3 4.5h-3Z"),
    # Services, learning, entertainment.
    "cross": (_("Doctors and hospitals"), "M3.7 1h2.6v2.7H9v2.6H6.3V9H3.7V6.3H1V3.7h2.7Z"),
    "mortar": (_("Apothecaries and herbalists"), "M1 4.5h8C9 6.6 8 7.6 6.8 8v1H3.2V8C2 7.6 1 6.6 1 4.5ZM5.2 4 7.6.8l1 "
               ".7-2 2.5Z"),
    "drop": (_("Baths and water"), "M5 .8C6.6 3 8 4.6 8 6.3a3 3 0 0 1-6 0C2 4.6 3.4 3 5 .8Z"),
    "university": (_("Learning and books"), "M1 2.5h3.6c.2 0 .4.2.4.4V9c-.4-.5-1-.7-1.6-.7H1Zm8 0H5.4c-.2 0-.4.2-.4"
                   ".4V9c.4-.5 1-.7 1.6-.7H9Z"),
    "star": (_("Magic"), "M5 .6l1.3 3 3.2.3L7.1 6l.7 3.2L5 7.5 2.2 9.2 2.9 6 .5 3.9l3.2-.3Z"),
    "mask": (_("Theatre and spectacle"), "M1.5 1.8c2.3.8 4.7.8 7 0v3.4c0 2.2-1.6 3.7-3.5 4-1.9-.3-3.5-1.8-3.5-4ZM2.7 "
             "3.7v.9h1.6v-.9ZM5.7 3.7v.9h1.6v-.9ZM3.2 6c.2 1.2.9 1.8 1.8 1.8S6.6 7.2 6.8 6C5.7 6.8 4.3 6.8 3.2 6Z"),
    "dice": (_("Gambling"), "M1.5 1.5h7v7h-7ZM2.7 3.3a.6.6 0 1 0 1.2 0 .6.6 0 1 0-1.2 0ZM4.4 5a.6.6 0 1 0 1.2 0 .6"
             ".6 0 1 0-1.2 0ZM6.1 6.7a.6.6 0 1 0 1.2 0 .6.6 0 1 0-1.2 0Z"),
    # The buildings of the peoples.
    "tree": (_("Groves"), "M5 .6C6.8.6 7.9 1.8 7.8 3.1 8.8 3.5 9.2 4.5 8.8 5.4 8.4 6.4 7.2 6.8 5.6 6.6V8.5H7V9.4H3V8.5H4.4V6.6"
             "C2.8 6.8 1.6 6.4 1.2 5.4.8 4.5 1.2 3.5 2.2 3.1 2.1 1.8 3.2.6 5 .6Z"),
    "gear": (_("Inventors"), "M4.3.8H5.7L5.9 2 6.9 2.4 7.9 1.7 8.6 2.6 7.9 3.4 8.2 4.3 9.3 4.5V5.7L8.1 5.9 7.7 6.8 8.4 7.8 "
             "7.5 8.6 6.6 7.9 5.7 8.2 5.5 9.3H4.3L4.1 8.1 3.1 7.7 2.2 8.4 1.4 7.5 2.1 6.6 1.8 5.7.7 5.5V4.3L1.9 4.1 2.3 3.2 "
             "1.6 2.3 2.5 1.4 3.4 2.1 4.1 1.9ZM5 3.4A1.6 1.6 0 1 0 5 6.6 1.6 1.6 0 1 0 5 3.4Z"),
    "pot": (_("Kitchens"), "M1.2 4.2H8.8V5.1H8.2V7.4A1.7 1.7 0 0 1 6.5 9.1H3.5A1.7 1.7 0 0 1 1.8 7.4V5.1H1.2ZM3.2 3.4C2.6 "
            "2.5 3.8 2 3.2 1H4C4.6 2 3.4 2.5 4 3.4ZM6 3.4C5.4 2.5 6.6 2 6 1H6.8C7.4 2 6.2 2.5 6.8 3.4Z"),
    "ring": (_("Fighting pits"), "M1 2H1.9V3H8.1V2H9V9H8.1V7.6H1.9V9H1ZM1.9 3.8V4.9H8.1V3.8ZM1.9 5.7V6.8H8.1V5.7Z"),
    "rings": (_("Schools of two peoples"), "M3.6 2.2A2.8 2.8 0 1 0 3.6 7.8 2.8 2.8 0 1 0 3.6 2.2ZM3.6 3.1A1.9 1.9 0 1 1 "
              "3.6 6.9 1.9 1.9 0 1 1 3.6 3.1ZM6.4 2.2A2.8 2.8 0 1 1 6.4 7.8 2.8 2.8 0 1 1 6.4 2.2ZM6.4 3.1A1.9 1.9 0 1 0 6.4 "
              "6.9 1.9 1.9 0 1 0 6.4 3.1Z"),
    "scroll": (_("Archives"), "M2.2 1H8.8V2.4H7.8V7.6A1.4 1.4 0 0 1 6.4 9H1V7.6H2.2ZM3.4 2.8V3.5H6.6V2.8ZM3.4 4.4V5.1H6.6V4.4Z"
               "M3.4 6V6.7H6.6V6Z"),
    # Mostly for the owner's own markers.
    "pin": (_("Place"), "M5 .6a3.2 3.2 0 0 1 3.2 3.2C8.2 5.9 6.2 7.6 5 9.5 3.8 7.6 1.8 5.9 1.8 3.8A3.2 3.2 0 0 1 5 "
            ".6ZM3.8 3.8a1.2 1.2 0 1 0 2.4 0 1.2 1.2 0 1 0-2.4 0Z"),
    "flag": (_("Flag"), "M2 .8h.9v8.6H2ZM3.3 1.2h5.4L7.2 3.3l1.5 2.1H3.3Z"),
    "question": (_("Question"), "M2.6 3.4C2.6 1.8 3.6.9 5.1.9s2.5.9 2.5 2.3c0 1.9-1.9 2-1.9 3.5H4.4c0-2 1.8-2.2 "
                 "1.8-3.4 0-.7-.4-1.1-1.1-1.1S4 2.6 4 3.4ZM4.3 7.5h1.5V9H4.3Z"),
    "warning": (_("Danger"), "M4.1.8h1.8l-.3 5.6H4.4ZM4.2 7.4h1.6V9H4.2Z"),
    "skull": (_("Crime and death"), "M5 .9C2.7.9 1.2 2.4 1.2 4.4c0 1.4.7 2.3 1.6 2.9v1.6h4.4V7.3c.9-.6 1.6-1.5 1.6-2.9"
              "C8.8 2.4 7.3.9 5 .9ZM2.5 4.5a.9.9 0 1 1 1.8 0 .9.9 0 1 1-1.8 0ZM5.7 4.5a.9.9 0 1 1 1.8 0 .9.9 0 1 1-1.8 "
              "0ZM5 5.5l.6 1.1H4.4Z"),
    "chest": (_("Treasure"), "M1 4.2C1 2.7 2 2 3.2 2h3.6C8 2 9 2.7 9 4.2v.3H1ZM1 5.1h3.2v1.2h1.6V5.1H9v3.4H1Z"),
    "eye": (_("Lookout"), "M.5 5C2 2.9 3.4 2.1 5 2.1S8 2.9 9.5 5C8 7.1 6.6 7.9 5 7.9S2 7.1.5 5ZM3.2 5a1.8 1.8 0 1 0 "
            "3.6 0 1.8 1.8 0 1 0-3.6 0ZM4.2 5a.8.8 0 1 0 1.6 0 .8.8 0 1 0-1.6 0Z"),
    "house": (_("House"), "M5 1l4.4 4H8.2v4H6V6.2H4V9H1.8V5H.6Z"),
    "tent": (_("Camp"), "M5 1.2 9.5 9H6.3L5 5.8 3.7 9H.5Z"),
    "cave": (_("Cave or tunnel"), "M.6 9C.8 4.5 2.5 1.5 5 1.5S9.2 4.5 9.4 9H7.2C7.2 6.6 6.4 5 5 5S2.8 6.6 2.8 9Z"),
}


def symbol_choices():
    """For the models' fields: (key, name). A function, so that a new symbol
    needs no migration."""
    return [(key, name) for key, (name, _path) in SYMBOLS.items()]


def symbol_label(key):
    return str(SYMBOLS[key][0]) if key in SYMBOLS else ""


def symbol_path(key):
    return SYMBOLS[key][1] if key in SYMBOLS else ""
