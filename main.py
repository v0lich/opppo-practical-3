import operator
import re
import shlex
import sys
from abc import ABC, abstractmethod
from pathlib import Path


class Artwork(ABC):
    """Общие данные любого произведения искусства."""

    def __init__(self, title: str, year: int):
        if not title.strip():
            raise ValueError("Название не должно быть пустым")
        if type(year) is not int:
            raise ValueError("Год должен быть целым числом")
        self.title = title
        self.year = year

    @property
    @abstractmethod
    def kind(self) -> str:
        """Машинное обозначение типа: painting или sculpture."""

    @abstractmethod
    def describe(self) -> str:
        """Текст для команды PRINT. Каждый подкласс реализует свой вариант."""


class Painting(Artwork):

    def __init__(self, title: str, year: int, artist: str):
        super().__init__(title, year)
        if not artist.strip():
            raise ValueError("Имя художника не должно быть пустым")
        self.artist = artist

    @property
    def kind(self) -> str:
        return "painting"

    def describe(self) -> str:
        return (f'Картина: "{self.title}"; год: {self.year}; '
                f'художник: {self.artist}')


class Sculpture(Artwork):

    def __init__(self, title: str, year: int, material: str):
        super().__init__(title, year)
        if not material.strip():
            raise ValueError("Материал не должен быть пустым")
        self.material = material

    @property
    def kind(self) -> str:
        return "sculpture"

    def describe(self) -> str:
        return (f'Скульптура: "{self.title}"; год: {self.year}; '
                f'материал: {self.material}')


class ArtCollection:
    """Контейнер на основе стандартного списка list."""

    def __init__(self):
        self._items: list[Artwork] = []

    def add(self, artwork: Artwork) -> None:
        self._items.append(artwork)

    def remove(self, field: str, operation: str, value: str) -> int:
        """Сначала проверяем условие, затем оставляем несовпавшие объекты."""
        fields = {"year", "title", "type", "artist", "material"}
        comparisons = {
            "==": operator.eq, "!=": operator.ne,
            "<": operator.lt, "<=": operator.le,
            ">": operator.gt, ">=": operator.ge,
        }
        if field not in fields:
            raise ValueError("Поле REM: year, title, type, artist или material")
        if operation not in comparisons:
            raise ValueError("Оператор REM: ==, !=, <, <=, > или >=")
        if field != "year" and operation not in {"==", "!="}:
            raise ValueError("Для строковых полей допустимы только == и !=")
        if field == "type" and value not in {"painting", "sculpture"}:
            raise ValueError("Тип в REM: painting или sculpture")

        expected = parse_year(value) if field == "year" else value
        attribute = "kind" if field == "type" else field
        compare = comparisons[operation]
        kept = []
        for item in self._items:
            # У скульптуры нет artist, у картины нет material.
            # Отсутствующее поле никогда не удовлетворяет условию, даже !=.
            if not hasattr(item, attribute):
                kept.append(item)
            elif not compare(getattr(item, attribute), expected):
                kept.append(item)
        removed = len(self._items) - len(kept)
        self._items = kept
        return removed

    def render(self) -> str:
        if not self._items:
            return "Контейнер пуст."
        lines = [f"Объектов: {len(self._items)}"]
        for number, item in enumerate(self._items, start=1):
            # Один вызов describe(), разные реализации у подклассов.
            lines.append(f"{number}. {item.describe()}")
        return "\n".join(lines)


def parse_year(text: str) -> int:
    """Принимаем целое число, включая отрицательные годы и ноль."""
    if not re.fullmatch(r"[+-]?[0-9]+", text):
        raise ValueError("Год должен быть целым числом")
    return int(text)


class CommandProcessor:
    """Разбирает текстовые команды и обращается к контейнеру."""

    def __init__(self, collection: ArtCollection):
        self.collection = collection

    def _parse_add(self, arguments: list[str]) -> Artwork:
        """Проверяет аргументы ADD и создаёт произведение."""
        if len(arguments) != 4:
            raise ValueError('Формат: ADD тип "название" год "художник/материал"')
        kind, title, year_text, detail = arguments
        year = parse_year(year_text)
        if kind == "painting":
            return Painting(title, year, detail)
        if kind == "sculpture":
            return Sculpture(title, year, detail)
        raise ValueError("Тип ADD: painting или sculpture")

    def execute(self, line: str) -> str | None:
        # shlex сохраняет слова в кавычках как один аргумент.
        parts = shlex.split(line, comments=True, posix=True)
        if not parts:
            return None
        command = parts[0]
        arguments = parts[1:]

        if command == "ADD":
            artwork = self._parse_add(arguments)
            self.collection.add(artwork)
            return "Добавлено: " + artwork.describe()

        if command == "REM":
            if len(arguments) != 3:
                raise ValueError(
                    'Формат: REM поле оператор значение; '
                    'например REM year < 1900'
                )
            removed = self.collection.remove(*arguments)
            return f"Удалено объектов: {removed}"

        if command == "PRINT":
            if arguments:
                raise ValueError("Команда PRINT не принимает аргументы")
            return self.collection.render()

        raise ValueError(f"Неизвестная команда: {command}")

    def process_file(self, path: Path) -> int:
        """Ошибочная строка не мешает обработать последующие команды."""
        errors = 0
        # utf-8-sig читает UTF-8 как с BOM (Блокнот), так и без него.
        with path.open(encoding="utf-8-sig") as source:
            for number, line in enumerate(source, start=1):
                try:
                    result = self.execute(line)
                    if result is not None:
                        print(result)
                except ValueError as error:
                    errors += 1
                    print(f"Строка {number}: ошибка: {error}")
        return errors


def main() -> int:
    if len(sys.argv) != 2:
        print("Запуск: python main.py путь_к_файлу_команд.txt")
        return 2
    processor = CommandProcessor(ArtCollection())
    try:
        errors = processor.process_file(Path(sys.argv[1]))
    except (OSError, UnicodeError) as error:
        print(f"Не удалось прочитать файл: {error}")
        return 2
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
