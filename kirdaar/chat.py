"""Talk in the terminal: python -m kirdaar.chat --character jonathan --chapter 4 --language hi"""
import argparse

from .book import Book
from .sarvam import Sarvam
from .talk import LANGUAGES, Conversation


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--book", default="dracula")
    p.add_argument("--character", default="jonathan")
    p.add_argument("--chapter", type=int, default=4)
    p.add_argument("--language", choices=LANGUAGES, default="en")
    a = p.parse_args()
    book = Book(a.book)
    talk = Conversation(book, Sarvam(), a.character, a.chapter, a.language)
    print(f"{talk.person['name']}, chapter {a.chapter}. Content note: {book.config['content_note']}\n")
    while True:
        try:
            message = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if message:
            print(f"\n{talk.person['name']}: {talk.say(message).text}\n")


if __name__ == "__main__":
    main()
