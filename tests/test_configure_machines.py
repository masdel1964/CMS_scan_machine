# -----------------------------------------------------------------------------
# Nome programma: test_configure_machines.py
# Data creazione: 2026-11-11
# Data ultima modifica: 2026-11-11
# Creatore: MaxDel & AI
# Note: Verifica dei comandi del configuratore per catalogo e aggiornamenti JSONB.
# -----------------------------------------------------------------------------
"""Test CLI senza connessioni al database o alle macchine."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from configure_machines import parser, changes_from_args


class ConfigureTests(unittest.TestCase):
    """Controlla la distinzione tra sostituzione, patch e selezione protocollo."""

    def test_protocol_selection(self):
        """La selezione per codice non deve essere confusa con la FK numerica."""
        args = parser().parse_args(['set', '3', '--protocol', 'OPC_UA',
                                    '--merge-options', '{"timeout": 5}'])
        self.assertEqual(changes_from_args(args), {
            'protocol_code': 'OPC_UA', 'options_patch': {'timeout': 5}})
        args = parser().parse_args(['protocols', 'OPC_UA'])
        self.assertEqual(args.selector, 'OPC_UA')

    def test_conflicting_arguments(self):
        """Le modalità incompatibili vengono rifiutate prima di aprire il database."""
        combinations = [
            ['--protocol', 'OPC_UA', '--protocol-id', '1'],
            ['--protocol', 'OPC_UA', '--clear', 'protocol_id'],
            ['--merge-options', '{}', '--connection-options', '{}'],
            ['--merge-options', '{}', '--clear', 'connection_options'],
        ]
        for values in combinations:
            with self.subTest(values=values), self.assertRaises(ValueError):
                changes_from_args(parser().parse_args(['set', '3', *values]))

    def test_patch_from_file(self):
        """Il file permette di leggere una password senza inserirla negli argomenti CLI."""
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'options.json'
            path.write_text(json.dumps({'password': 'dummy-secret'}))
            args = parser().parse_args(['set', '3', '--merge-options-file', str(path)])
            self.assertEqual(changes_from_args(args), {'options_patch': {'password': 'dummy-secret'}})
            path.write_text('invalid')
            with self.assertRaisesRegex(ValueError, 'JSON non valido'):
                changes_from_args(args)


if __name__ == '__main__':
    unittest.main()
