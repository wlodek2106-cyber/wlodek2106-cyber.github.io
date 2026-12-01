"""Read-only SPL account diagnostics using upstream Solana.py.
The canonical token account is derived locally; no keys, signing or broadcasts.
"""
from payment_policy import TREASURY,USDC_MINT
from native_sol import rpc_call
from solders.pubkey import Pubkey
from spl.token.instructions import get_associated_token_address
from spl.token.constants import TOKEN_PROGRAM_ID

def canonical_usdc_account():
    return str(get_associated_token_address(Pubkey.from_string(TREASURY),Pubkey.from_string(USDC_MINT)))

def usdc_account_status(network_verified=False):
    if network_verified is not True:return "network_unverified"
    try:
        account=rpc_call("getAccountInfo",[canonical_usdc_account(),{"encoding":"jsonParsed","commitment":"finalized"}])
        value=account["value"]
        if value is None:return "not_created"
        info=value["data"]["parsed"]["info"]
        if (value["owner"]!=str(TOKEN_PROGRAM_ID) or value["data"]["parsed"]["type"]!="account" or
            info["owner"]!=TREASURY or info["mint"]!=USDC_MINT or info["tokenAmount"]["decimals"]!=6):
            return "invalid_account"
        return "ready" if info["state"]=="initialized" else "not_initialized"
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RuntimeError,IndexError):
        return "unavailable"
