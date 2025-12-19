import ccxt.async_support as ccxt
import time
import hmac
import hashlib
import json
import aiohttp
import types
from urllib.parse import urlencode
async def create_binance_testnet_instance(api_key, secret):
    """
    Creates a Binance instance compatible with Futures Testnet 
    by monkey-patching fetch_balance and fetch_ticker.
    """
    exchange = ccxt.binance({
        'apiKey': api_key,
        'secret': secret,
        'options': {
            'defaultType': 'future', 
            'adjustForTimeDifference': True
        }
    })
    # Enable sandbox mode (sets public URLs correctly for load_markets)
    if hasattr(exchange, 'set_sandbox_mode'):
        exchange.set_sandbox_mode(True)
    # ------------------------------------------------------------------
    # PATCH 1: fetch_balance (Bypass "NotSupported" error)
    # ------------------------------------------------------------------
    async def patched_fetch_balance(self, params={}):
        timestamp = int(time.time() * 1000)
        payload = {
            'timestamp': timestamp,
            'recvWindow': 60000,
            **params
        }
        
        # Manual Signature (HMAC SHA256)
        query_string = urlencode(payload)
        signature = hmac.new(
            self.secret.encode('utf-8'),
            query_string.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        
        full_url = f"https://testnet.binancefuture.com/fapi/v2/account?{query_string}&signature={signature}"
        
        headers = {
            'X-MBX-APIKEY': self.apiKey,
            'Content-Type': 'application/json'
        }
        
        # Direct Request (Bypassing CCXT internal request)
        async with aiohttp.ClientSession() as session:
            async with session.get(full_url, headers=headers, ssl=False) as response:
                text = await response.text()
                if response.status != 200:
                    raise Exception(f"Balance Fetch Failed: {text}")
                data = json.loads(text)
                
        # Use CCXT's parser to return standard format
        return self.parse_balance(data)
    # ------------------------------------------------------------------
    # PATCH 2: fetch_ticker (Fix "Invalid Api-Key ID" on public endpoints)
    # ------------------------------------------------------------------
    async def patched_fetch_ticker(self, symbol, params={}):
        # Self-Healing: Ensure markets are loaded before accessing IDs
        if not self.markets:
            await self.load_markets()
            
        market = self.market(symbol)
        market_id = market['id']
        
        # Direct Public Request (No Headers to avoid API Key errors)
        url = f"https://testnet.binancefuture.com/fapi/v1/ticker/24hr?symbol={market_id}"
        
        async with aiohttp.ClientSession() as session:
            async with session.get(url, ssl=False) as response:
                text = await response.text()
                if response.status != 200:
                    raise Exception(f"Ticker Fetch Failed: {text}")
                data = json.loads(text)
                
        return self.parse_ticker(data, market)
    # Apply Patches
    exchange.fetch_balance = types.MethodType(patched_fetch_balance, exchange)
    exchange.fetch_ticker = types.MethodType(patched_fetch_ticker, exchange)
    
    return exchange
# Usage Example
import asyncio
async def main():
    api_key = "YOUR_TESTNET_KEY"
    secret = "YOUR_TESTNET_SECRET"
    
    exchange = await create_binance_testnet_instance(api_key, secret)
    
    try:
        # Load Markets (Works via standard CCXT sandbox URL)
        await exchange.load_markets()
        
        # Fetch Ticker (Patched)
        ticker = await exchange.fetch_ticker('BTC/USDT')
        print(f"Price: {ticker['last']}")
        
        # Fetch Balance (Patched)
        balance = await exchange.fetch_balance()
        print(f"USDT Free: {balance['USDT']['free']}")
        
    finally:
        await exchange.close()
if __name__ == "__main__":
    asyncio.run(main())
