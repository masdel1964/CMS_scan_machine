# -----------------------------------------------------------------------------
# Nome programma: test_scanner_parameters.py
# Data creazione: 2026-11-11
# Data ultima modifica: 2026-11-11
# Creatore: MaxDel & AI
# Note: Verifica della lettura del periodo di scansione dal file esterno.
# -----------------------------------------------------------------------------
"""Test senza database, acquisizioni o modifiche del file parameters.conf reale."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scan_machines_start import PARAMETERS_FILE, read_interval_seconds, run


class ParameterTests(unittest.TestCase):
    """Controlla valori validi, errori e arresto prima dell'apertura database."""

    def test_valid_values(self):
        """Legge commenti, interi e decimali da un file esplicito."""
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'parameters.conf'
            for value in ('1', '5', '2.5'):
                path.write_text(f'# Commento\nREAD_INTERVAL_SECONDS = {value}\n')
                self.assertEqual(read_interval_seconds(path), float(value))
        self.assertTrue(PARAMETERS_FILE.is_absolute())

    def test_invalid_or_missing_file(self):
        """Non accetta file mancanti, duplicati, sezioni o periodi fuori limite."""
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'parameters.conf'
            with self.assertRaises(ValueError):
                read_interval_seconds(path)
            for content in ('', 'READ_INTERVAL_SECONDS = text', 'READ_INTERVAL_SECONDS = 0',
                            'READ_INTERVAL_SECONDS = -1', 'READ_INTERVAL_SECONDS = nan',
                            'READ_INTERVAL_SECONDS = inf', 'READ_INTERVAL_SECONDS = 0.5',
                            'READ_INTERVAL_SECONDS = 5\nREAD_INTERVAL_SECONDS = 6',
                            '[other]\nREAD_INTERVAL_SECONDS = 5'):
                path.write_text(content)
                with self.subTest(content=content), self.assertRaises(ValueError):
                    read_interval_seconds(path)

    def test_invalid_configuration_blocks_database(self):
        """Un errore nel file impedisce di aprire connessioni e avviare letture."""
        with patch('scan_machines_start.read_interval_seconds', side_effect=ValueError('file non valido')), \
             patch('scan_machines_start.database_connect') as connect:
            with self.assertRaises(ValueError):
                run()
            connect.assert_not_called()


if __name__ == '__main__':
    unittest.main()
