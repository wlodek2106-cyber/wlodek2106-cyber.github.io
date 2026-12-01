"""Pure unsigned native SOL payment construction for a future wallet adapter.
Use only trusted server invoice fields and a network-verified recent blockhash.
No RPC, no private keys, no signing, no broadcast and no public endpoint.
"""
from solders.pubkey import Pubkey
from solders.hash import Hash
from solders.instruction import AccountMeta,Instruction
from solders.message import Message
from solders.system_program import transfer,ID
from solders.transaction import Transaction

def unsigned_sol_transfer(payer,recipient,reference,lamports,blockhash):
    if type(lamports) is not int or not 0<lamports<2**63:
        raise ValueError("Invalid payment amount")
    if any(not isinstance(value,str) or len(value)>44 for value in (payer,recipient,reference,blockhash)):
        raise ValueError("Invalid payment address or blockhash")
    try:
        payer,recipient,reference=(Pubkey.from_string(v) for v in (payer,recipient,reference))
        recent=Hash.from_string(blockhash)
    except Exception as exc:
        raise ValueError("Invalid address or blockhash") from exc
    if len({payer,recipient,reference,ID})!=4 or not payer.is_on_curve():
        raise ValueError("Conflicting payment addresses")
    if recent==Hash.default():raise ValueError("Invalid recent blockhash")
    ix=transfer({"from_pubkey":payer,"to_pubkey":recipient,"lamports":lamports})
    ix=Instruction(ix.program_id,ix.data,list(ix.accounts)+[AccountMeta(reference,False,False)])
    msg=Message.new_with_blockhash([ix],payer,recent)
    tx=Transaction.new_unsigned(msg)
    tx.sanitize()
    return tx
