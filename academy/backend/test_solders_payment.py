"""Offline runtime integration using upstream Solders LiteSVM.
No RPC, no production key, no real SOL, no network side effects.
"""
import unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from solders.account import Account
from solders.instruction import AccountMeta,Instruction
from solders.keypair import Keypair
from solders.litesvm import LiteSVM
from solders.message import Message
from solders.pubkey import Pubkey
from solders.system_program import transfer,ID
from solders.transaction import VersionedTransaction
from solders.transaction_metadata import TransactionMetadata
from native_sol import ALPHABET,match_reason,decode58
from checkout import reference_key

def base58(raw):
    n=int.from_bytes(raw,"big");out=""
    while n:
        n,i=divmod(n,58);out=ALPHABET[i]+out
    return "1"*(len(raw)-len(raw.lstrip(b"\0")))+out

class SoldersPaymentTests(unittest.TestCase):
    def test_reference_codec(self):
        refs={reference_key() for _ in range(32)}
        self.assertEqual(len(refs),32)
        for ref in refs:
            self.assertEqual(bytes(Pubkey.from_string(ref)),decode58(ref))
            self.assertEqual(len(decode58(ref)),32)

    def test_signed_local_transfer_with_and_without_reference(self):
        for include_reference in (True,False):
            svm=LiteSVM()
            payer=Keypair()
            recipient=Pubkey.new_unique()
            ref=Pubkey.from_string(reference_key())
            self.assertIsInstance(svm.airdrop(payer.pubkey(),1_000_000_000),TransactionMetadata)
            svm.set_account(ref,Account(lamports=1_000_000,data=b"",owner=ID))
            instruction=transfer({"from_pubkey":payer.pubkey(),"to_pubkey":recipient,"lamports":1_000_000})
            if include_reference:
                instruction=Instruction(instruction.program_id,instruction.data,
                    list(instruction.accounts)+[AccountMeta(ref,False,False)])
            msg=Message.new_with_blockhash([instruction],payer.pubkey(),svm.latest_blockhash())
            signed=VersionedTransaction(msg,[payer])
            keys=list(msg.account_keys)
            pre=[svm.get_balance(k) or 0 for k in keys]
            self.assertIsInstance(svm.send_transaction(signed),TransactionMetadata)
            post=[svm.get_balance(k) or 0 for k in keys]
            self.assertEqual(svm.get_balance(recipient),1_000_000)
            stamp=datetime.now(timezone.utc)
            sig=str(signed.signatures[0])
            header=msg.header
            tx={"blockTime":int(stamp.timestamp()),"meta":{"err":None,"preBalances":pre,"postBalances":post},
                "transaction":{"signatures":[sig],"message":{"accountKeys":[str(k) for k in keys],
                "header":{"numRequiredSignatures":header.num_required_signatures,
                          "numReadonlySignedAccounts":header.num_readonly_signed_accounts,
                          "numReadonlyUnsignedAccounts":header.num_readonly_unsigned_accounts},
                "instructions":[{"programIdIndex":ix.program_id_index,"accounts":list(ix.accounts),"data":base58(bytes(ix.data))}
                                for ix in msg.instructions]}}}
            with patch("native_sol.TREASURY",str(recipient)):
                result=match_reason(tx,sig,1_000_000,str(ref),stamp-timedelta(seconds=1),stamp+timedelta(minutes=5))
                self.assertEqual(result,"verified" if include_reference else "missing_reference")
                if include_reference:
                    self.assertEqual(match_reason(tx,sig,1_000_001,str(ref),stamp-timedelta(seconds=1),stamp+timedelta(minutes=5)),"wrong_amount")
