"""Every user-facing string in the launcher must have a translation in every catalog.

The UI is written in Portuguese and translated at display time (launcher_i18n.Localizer), keyed by the
Portuguese text. Changing a sentence in the code without updating the catalogs used to leave English
players with Portuguese text and nothing noticed. This test reads the launcher sources, collects the
literal strings passed to the UI (labels, buttons, dialogs, status lines, notify() and error messages)
and checks that each one is translated, directly or through a '{field}' template."""
import ast
import json
from pathlib import Path
import re
import string
import unittest

from launcher_i18n import LANGUAGES, SOURCE_LANGUAGE, Localizer

HERE = Path(__file__).resolve().parent
SOURCES = ('launcher.py', 'launcher_gui.py', 'stage_progress.py', 'display_settings.py', 'portable_tools.py', 'glass_picker.py')
UI_CALLS = {'label', 'button', 'small', 'side_label', 'notify', 'RuntimeError', 'ValueError', 'showinfo', 'showerror',
            'showwarning', 'askyesno', 'askyesnocancel', 'askokcancel', 'set', 'title', 'TextVariable'}
UI_KEYWORDS = {'text', 'value', 'title', 'message', 'label'}   # label: a step, shown as 'Executando: {operation}'
# Names, technical values and developer-only self-test messages: the same in every language.
LANGUAGE_NEUTRAL = {
    'DISGAEA D2', 'Disgaea D2', 'WIN PORT', 'Idioma / Language', 'DirectX 12', 'Vulkan (experimental)', 'vulkan', 'native',
    'Bundled English catalog is unavailable', 'Bundled Spanish catalog is unavailable', 'Payload ausente', 'SDK patch bytes changed during packaging',
    'Official release identity/profile mismatch', 'Parallel lifter pool did not run in the frozen launcher',
    'Embedded PKG/SELF regressions failed', 'Standalone profile isolation failed', 'Portable runtime loading probe missing',
    'Auxiliary did not create its log file', 'Auxiliary reuse failed', 'Automatic firmware installation incomplete',
}


def literal_strings(value):
    """String constants a UI argument can evaluate to: plain, 'x'.format(...) and conditional expressions."""
    if isinstance(value, ast.Call) and getattr(value.func, 'attr', '') == 'format' and isinstance(value.func.value, ast.Constant):
        value = value.func.value
    if isinstance(value, ast.IfExp):
        return literal_strings(value.body) + literal_strings(value.orelse)
    if isinstance(value, ast.JoinedStr):
        return [''.join(part.value if isinstance(part, ast.Constant) else '{x}' for part in value.values)]
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return [value.value]
    return []


def ui_strings(path):
    return ui_strings_in(ast.parse(path.read_text(encoding='utf-8')), path.name)


def ui_strings_in(tree, filename):
    found = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, 'attr', getattr(node.func, 'id', ''))
        values = list(node.args) if name in UI_CALLS else []
        values += [keyword.value for keyword in node.keywords if keyword.arg in UI_KEYWORDS]
        for value in values:
            for text in literal_strings(value):
                if re.search(r'[A-Za-zÀ-ÿ]{3}', text):
                    found.setdefault(text, f'{filename}:{node.lineno}')
    return found


def translated(translate, text):
    """In the current catalog, directly or through a template (a translation may equal the source)."""
    return text in translate.catalog or any(pattern.fullmatch(text) for pattern, _ in translate.templates)


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.strings = {}
        for name in SOURCES:
            self.strings.update(ui_strings(HERE / name))
        # game_files.py returns its reasons instead of showing them: every sentence in it reaches the player.
        source = (HERE / 'game_files.py').read_text(encoding='utf-8')
        documentation = {ast.get_docstring(node, clean=False) for node in ast.walk(ast.parse(source))
                         if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef))}
        for node in ast.walk(ast.parse(source)):
            if (isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value not in documentation and
                    re.match(r'[A-ZÀ-Ý]\S* .* ', node.value)):
                self.strings.setdefault(node.value, f'game_files.py:{node.lineno}')

        # Reasons for refusing a PKG: the Portuguese ones are for the player, the others are technical details.
        source = (HERE.parent / 'tools/import_owned_pkg.py').read_text(encoding='utf-8')
        package = next(node for node in ast.parse(source).body if isinstance(node, ast.ClassDef) and node.name == 'Package')
        for text, where in ui_strings_in(package, 'import_owned_pkg.py').items():
            if re.search(r'[À-ÿ]|ausente', text):
                self.strings.setdefault(text, where)

    def test_sources_are_scanned(self):
        self.assertGreater(len(self.strings), 150)
        self.assertIn('Liberar espaço', self.strings)

    def test_every_ui_string_is_translated_in_every_language(self):
        translate = Localizer()
        for language in LANGUAGES:
            if language == SOURCE_LANGUAGE:
                continue
            translate.language = language
            missing = [f'{where}: {text!r}' for text, where in sorted(self.strings.items(), key=lambda item: item[1])
                       if text not in LANGUAGE_NEUTRAL and not translated(translate, text)]
            self.assertEqual(missing, [], f'Untranslated in locales/{language}.json:\n' + '\n'.join(missing))

    def test_catalogs_have_the_same_keys_and_placeholders(self):
        catalogs = {code: json.loads((HERE / 'locales' / (code + '.json')).read_text(encoding='utf-8'))
                    for code in LANGUAGES if code != SOURCE_LANGUAGE}
        reference = catalogs['en']
        formatter = string.Formatter()
        fields = lambda value: sorted(field for _, field, _, _ in formatter.parse(value) if field)
        for code, catalog in catalogs.items():
            self.assertEqual(set(catalog), set(reference), code)
            for source, translated in catalog.items():
                self.assertEqual(fields(source), fields(translated), f'{code}: {source}')
                self.assertTrue(translated.strip(), f'{code}: empty translation for {source}')


if __name__ == '__main__':
    unittest.main()
