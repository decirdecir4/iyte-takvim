#!/usr/bin/env python3
"""Eski kısayol: artık her şeyi guncelle.py yapıyor.

    python3 calistir.py            # = python3 guncelle.py          (APIFY_TOKEN gerekir)
    python3 calistir.py --cekme    # = python3 guncelle.py --cekme  (çekmeden yeniden oluştur)
"""
import subprocess
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent
sys.exit(subprocess.run([sys.executable, str(KOK / "guncelle.py"), *sys.argv[1:]]).returncode)
