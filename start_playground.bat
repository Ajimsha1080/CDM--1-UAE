@echo off
title CDM-1 Developer Playground
echo Starting CDM-1 Developer Playground...
rem The text encoder (Arabic and English) and the dialect reader, as in the Docker image. To turn one off, delete its line.
if not defined CDM_TEXT_ENCODER (
  set CDM_TEXT_ENCODER=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
  set CDM_TEXT_ENCODER_REVISION=e8f8c211226b894fcb81acc59f3b34ba3efd5f42
)
if not defined CDM_NETWORK_DIALECT_READING set CDM_NETWORK_DIALECT_READING=1
python scripts/start_playground.py
pause
