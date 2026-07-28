#!/usr/bin/env python3
"""
Test script to verify scrapers work before deployment.
Run: python test_scraper.py
"""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from bot import CurrencyScraper


async def test_scraper():
    print("🔍 Testing currency scrapers...\n")
    
    scraper = CurrencyScraper()
    
    try:
        # Test each source individually
        print("📡 Testing TGJU.org...")
        tgju_rates = await scraper.fetch_tgju()
        for r in tgju_rates:
            print(f"  ✅ {r.source_name} - {r.currency.upper()}: {r.price:,} ریال")
        if not tgju_rates:
            print("  ⚠️ No rates fetched")
        
        print("\n📡 Testing AlanChand.com...")
        alan_rates = await scraper.fetch_alanchand()
        for r in alan_rates:
            print(f"  ✅ {r.source_name} - {r.currency.upper()}: {r.price:,} ریال")
        if not alan_rates:
            print("  ⚠️ No rates fetched")
        
        # Test all together
        print("\n📡 Testing all sources concurrently...")
        all_rates = await scraper.fetch_all()
        print(f"\n📊 Total fetched: {len(all_rates)} rates from {len(set(r.source for r in all_rates))} sources")
        
        for r in all_rates:
            print(f"  • {r.source_name} | {r.currency.upper()} | {r.price:,} ریال | {r.timestamp}")
        
        print("\n✅ All tests completed!")
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await scraper.close()


if __name__ == "__main__":
    asyncio.run(test_scraper())