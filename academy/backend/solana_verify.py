"""Fail-closed finalized SPL USDC payment verification on Solana Mainnet."""
from payment_policy import TREASURY,USDC_MINT,validate_amount
from native_sol import decode58,mainnet_ready,rpc_call

TOKEN_PROGRAM="TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"

def matches_usdc(tx,signature,expected,reference,created_at,expires_at):
    """Check a single raw RPC snapshot, including lookup-table accounts."""
    try:
        if type(expected) is not int or expected<=0 or len(decode58(signature))!=64 or len(decode58(reference))!=32:
            return False
        if reference in (TREASURY,USDC_MINT,TOKEN_PROGRAM):return False
        if not tx or tx["meta"]["err"] is not None:return False
        timestamp=tx.get("blockTime")
        if type(timestamp) is not int or not int(created_at.timestamp())<=timestamp<=int(expires_at.timestamp()):return False
        if tx["transaction"]["signatures"][0]!=signature:return False
        meta=tx["meta"];msg=tx["transaction"]["message"]
        static=msg["accountKeys"];loaded=meta.get("loadedAddresses") or {}
        writable=loaded.get("writable",[]);readonly=loaded.get("readonly",[])
        addresses=static+writable+readonly
        if len(set(addresses))!=len(addresses) or reference not in addresses:return False
        h=msg["header"];signers=h["numRequiredSignatures"];rs=h["numReadonlySignedAccounts"];ru=h["numReadonlyUnsignedAccounts"]
        if not (0<signers<=len(static) and 0<=rs<signers and 0<=ru<=len(static)-signers):return False
        r=addresses.index(reference)
        if r<len(static):
            if r<signers or r<len(static)-ru:return False
        elif r<len(static)+len(writable):return False

        def balances(items):
            result={}
            for b in items:
                if b.get("owner")!=TREASURY or b.get("mint")!=USDC_MINT:continue
                i=b["accountIndex"];v=b["uiTokenAmount"]
                if type(i) is not int or not 0<=i<len(addresses) or i in result or v["decimals"]!=6:
                    raise ValueError("Invalid USDC balance")
                amount=v["amount"]
                if not isinstance(amount,str) or not amount.isascii() or not amount.isdigit() or len(amount)>20:
                    raise ValueError("Invalid USDC amount")
                result[i]=int(amount)
            return result
        before=balances(meta["preTokenBalances"]);after=balances(meta["postTokenBalances"])
        if not validate_amount(expected,sum(after.values())-sum(before.values())):return False
        matched=0
        for ix in msg["instructions"]:
            pi=ix["programIdIndex"]
            if type(pi) is not int or not 0<=pi<len(addresses):return False
            if addresses[pi]!=TOKEN_PROGRAM:continue
            accounts=ix["accounts"]
            if any(type(i) is not int or not 0<=i<len(addresses) for i in accounts):return False
            data=decode58(ix["data"])
            if len(data)==9 and data[0]==3:
                dest_i=1;minimum=3
            elif len(data)==10 and data[0]==12 and data[9]==6 and len(accounts)>=4 and addresses[accounts[1]]==USDC_MINT:
                dest_i=2;minimum=4
            else:continue
            if len(accounts)<=minimum or r not in accounts[minimum:]:continue
            dest=accounts[dest_i]
            if dest not in after or int.from_bytes(data[1:9],"little")!=expected:return False
            matched+=1
        return matched==1
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OverflowError):
        return False

def verify_usdc(signature,expected,reference,created_at,expires_at):
    if len(decode58(signature))!=64:raise ValueError("Invalid signature")
    if not mainnet_ready():raise RuntimeError("Solana mainnet verification unavailable")
    tx=rpc_call("getTransaction",[signature,{"encoding":"json","commitment":"finalized","maxSupportedTransactionVersion":0}],15)
    return matches_usdc(tx,signature,expected,reference,created_at,expires_at)
