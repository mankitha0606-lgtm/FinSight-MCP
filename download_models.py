"""Run once so the first question isn't slow: downloads FinBERT (about 440 MB)."""
from transformers import pipeline

pipeline("text-classification", model="ProsusAI/finbert")
print("FinBERT is ready.")