"""Проверки поведения. Запуск: python -m unittest -v."""

import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from main import ArtCollection, Artwork, CommandProcessor, Painting, Sculpture


class ArtworkTests(unittest.TestCase):
    def test_base_class_is_abstract(self):
        with self.assertRaises(TypeError):
            # Проверяем запрет на создание экземпляра абстрактного класса.
            Artwork("Название", 2000)  # type: ignore[abstract]

    def test_both_subclasses_share_base(self):
        for item in [
            Painting("Этюд", 2000, "Анна"),
            Sculpture("Фигура", 2001, "глина"),
        ]:
            self.assertIsInstance(item, Artwork)
            self.assertIn(item.title, item.describe())

    def test_empty_fields_are_rejected(self):
        for constructor, arguments in [
            (Painting, (" ", 2000, "Автор")),
            (Painting, ("Этюд", 2000, "")),
            (Sculpture, ("Фигура", 2000, " ")),
        ]:
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                constructor(*arguments)

        # Намеренно передаём год неверного типа и проверяем ValueError.
        with self.assertRaises(ValueError):
            Sculpture("Фигура", 2000.5, "глина")  # type: ignore[arg-type]


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.collection = ArtCollection()
        self.processor = CommandProcessor(self.collection)

    def execute(self, command):
        return self.processor.execute(command)

    def seed(self):
        self.execute('ADD painting "Первая" 1999 "Анна"')
        self.execute('ADD painting "Вторая" 2000 "Борис"')
        self.execute('ADD sculpture "Третья" 2001 "бронза"')

    def test_quoted_names_and_order(self):
        self.execute('ADD painting "Название с пробелами" 1999 "Имя Фамилия"')
        self.execute('ADD sculpture "Другая работа" 2000 "белый мрамор"')
        result = self.execute('PRINT')
        self.assertIn('художник: Имя Фамилия', result)
        self.assertIn('материал: белый мрамор', result)
        self.assertLess(
            result.index('Название с пробелами'), result.index('Другая работа')
        )

    def test_all_six_numeric_operators(self):
        for operation, count in [
            ('==', 1), ('!=', 2), ('<', 1), ('<=', 2), ('>', 1), ('>=', 2),
        ]:
            with self.subTest(operation=operation):
                self.setUp()
                self.seed()
                self.assertEqual(
                    self.execute(f'REM year {operation} 2000'),
                    f'Удалено объектов: {count}',
                )
                result = self.execute('PRINT')
                expected_names = {
                    '==': ['Первая', 'Третья'], '!=': ['Вторая'],
                    '<': ['Вторая', 'Третья'], '<=': ['Третья'],
                    '>': ['Первая', 'Вторая'], '>=': ['Первая'],
                }[operation]
                for name in ['Первая', 'Вторая', 'Третья']:
                    self.assertEqual(name in result, name in expected_names)

    def test_string_fields(self):
        for condition, count in [('title == "Вторая"', 1), ('type == painting', 2),
                                 ('artist == "Анна"', 1), ('material == "бронза"', 1),
                                 ('type != painting', 1), ('title != "Вторая"', 2)]:
            with self.subTest(condition=condition):
                self.setUp()
                self.seed()
                self.assertEqual(
                    self.execute('REM ' + condition), f'Удалено объектов: {count}'
                )

    def test_missing_field_is_not_a_match_even_for_not_equal(self):
        self.seed()
        self.assertEqual(self.execute('REM artist != "Анна"'), 'Удалено объектов: 1')
        self.assertIn('Третья', self.execute('PRINT'))
        self.assertIn('Первая', self.execute('PRINT'))
        self.assertEqual(
            self.execute('REM material != "камень"'), 'Удалено объектов: 1'
        )
        self.assertIn('Первая', self.execute('PRINT'))

    def test_adjacent_duplicate_matches_are_all_deleted(self):
        for _ in range(3):
            self.execute('ADD sculpture "Фигура" 2000 "бронза"')
        self.assertEqual(self.execute('REM year == 2000'), 'Удалено объектов: 3')
        self.assertEqual(self.execute('PRINT'), 'Контейнер пуст.')

    def test_empty_collection_and_no_matches(self):
        self.assertEqual(self.execute('PRINT'), 'Контейнер пуст.')
        self.assertEqual(self.execute('REM year < 0'), 'Удалено объектов: 0')
        self.seed()
        before = self.execute('PRINT')
        self.assertEqual(self.execute('REM year < 0'), 'Удалено объектов: 0')
        self.assertEqual(self.execute('PRINT'), before)

    def test_negative_and_zero_years(self):
        self.execute('ADD sculpture "Древняя" -100 "глина"')
        self.execute('ADD sculpture "Нулевая" 0 "глина"')
        self.assertEqual(self.execute('REM year < 0'), 'Удалено объектов: 1')
        self.assertIn('год: 0', self.execute('PRINT'))

    def test_comments_and_hash_inside_quotes(self):
        self.assertIsNone(self.execute('# комментарий'))
        self.assertIsNone(self.execute('   '))
        self.execute('ADD painting "Работа #1" 2000 "Автор" # комментарий')
        self.assertIn('Работа #1', self.execute('PRINT'))

    def test_invalid_commands_do_not_change_collection(self):
        self.seed()
        before = self.execute('PRINT')
        commands = [
            'ADD photo "Фото" 2000 "Автор"', 'ADD painting "Картина" 1.5 "Автор"',
            'ADD painting "Картина" 2e3 "Автор"', 'ADD painting "" 2000 "Автор"',
            'ADD sculpture "Фигура" 2000 ""', 'ADD painting "Название" 2000',
            'ADD painting "Нет конца', 'REM year == текст', 'REM year <> 2000',
            'REM unknown == x', 'REM title > "Название"', 'REM type == photo',
            'REM year', 'PRINT extra', 'DELETE',
        ]
        for command in commands:
            with self.subTest(command=command), self.assertRaises(ValueError):
                self.execute(command)
            self.assertEqual(self.execute('PRINT'), before)

    def test_utf8_bom_file_continues_after_error(self):
        with TemporaryDirectory(dir=Path(__file__).parent) as directory:
            path = Path(directory) / 'команды.txt'
            path.write_text(
                'WRONG\nADD painting "Этюд" 2000 "Анна"\nPRINT\n',
                encoding='utf-8-sig',
            )
            output = StringIO()
            with redirect_stdout(output):
                errors = self.processor.process_file(path)
            self.assertEqual(errors, 1)
            self.assertIn('Строка 1: ошибка:', output.getvalue())
            self.assertIn('Объектов: 1', output.getvalue())


if __name__ == '__main__':
    unittest.main()
