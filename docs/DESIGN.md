# Design

**Each book brings its own world.** Outside a book the page is plain paper. Inside one, the paper, the
dark ground, the ink and the pencil change together. They are set in one place, at the top of `web/style.css`,
as `[data-book=...]`: `--paper --ink --soft --pencil` for reading, `--ground --on --on-soft --glow` for the pool
where people wait.

**Type.** Rozha One for titles (it has Latin and Devanagari), Literata for reading, Mukta for buttons and small text, Kalam for
the pencil. Tiro and Mukta Vaani carry Hindi, Marathi and Gujarati. All are open fonts served from `web/fonts`.

**Talking sits between the calm page and a cartoon.** The first version was too stiff and the second, all thick outlines and smiling garlic, too
childish. It now uses the book's own colours, soft speech bubbles and a few small doodles (`web/art/bits`). People are faceless on the page, and
their faces wake up when you talk to them: small eyes that blink, and a mouth that opens with their real voice.

**Light and dark.** Light is the default. The moon or sun at the top of every screen switches, and the choice is remembered.

**Pencil.** Strokes and handwriting are marks a reader made in their own book: a ring round a word, an underline,
where you are, what you say. The book and its people are always printed.

**Loose, not messy.** Titles step across the page, pictures lean a degree or two and run off one edge, people sit on
alternate sides, chapters are beads on a road. The reading page is the exception: straight, quiet, one column.

**Movement.** Slow and small: clouds drift, a window flickers, portraits breathe, strokes are drawn once. A character's mouth
and the blob behind them follow their real voice, and the microphone follows yours. All of it stops for people who ask their device for less motion.

## Pictures

Drawn by `tools/draw.py` as flat cut paper. A new picture follows these rules:

- **Scene**: 480 by 640. Layers from back to front named `stars moon clouds far mid rock life near`, so the page can move them. Sky,
  one large sun or moon in the accent colour, one landmark, one tiny sign of life, a dark foreground. Eight or so colours.
- **Person**: 240 by 280, in `back body head`. Light from the left, a darker half on the right. **No face** on the
  page, as readers have their own; a simple one in the `face` group for the talk screen. The person is told by hair, clothes and one object from the book.

Sarvam 105B was tried on 25 December. Asked to draw, it did not finish a scene in 4,000 tokens, and its portrait was a few grey blocks.
Asked to *choose* parts for a picture (time of day, landmark, hair, clothes, one object, colours), it gave sensible answers for
three books in seconds, for about ₹0.1 or less each. So pictures for books that readers add are put together from a drawn
kit, `kirdaar/art.py`, with 105B choosing the parts: six colour worlds, eight kinds of land, eleven landmarks, and people by age, skin, hair, hat, clothes and one object.

## One window, no scrolling

Every screen is exactly the size of the window. Books are swiped, chapters are turned a page at a time (two columns when there is room), and
chapters and people open as panels over the book. Only a long talk, or a long form on a small screen, moves inside its own space.
