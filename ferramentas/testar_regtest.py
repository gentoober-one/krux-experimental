"""Confere uma assinatura do APK no Bitcoin Core em regtest descartável e isolado."""
import argparse
import base64
import hashlib
import json
import re
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from testar_carteira import carregar_nucleo


def conferir(condicao, mensagem):
    if not condicao:
        raise ValueError(mensagem)


def conferir_binarios(opcoes):
    if opcoes.pacote_core is None:
        return {}
    arquivo = opcoes.pacote_core
    nome = re.fullmatch(r"bitcoin-([0-9.]+)-win64\.zip", arquivo.name)
    conferir(nome is not None, "Nome do pacote portátil do Bitcoin Core inesperado.")
    somas = arquivo.with_name("SHA256SUMS").read_text(encoding="ascii").splitlines()
    linha, = (linha.split() for linha in somas if linha.split()[-1] == arquivo.name)
    with arquivo.open("rb") as dados:
        conferir(hashlib.file_digest(dados, "sha256").hexdigest() == linha[0], "SHA-256 do ZIP divergente.")
    with zipfile.ZipFile(arquivo) as pacote:
        for binario in (opcoes.bitcoind, opcoes.bitcoin_cli):
            entrada = "bitcoin-" + nome[1] + "/bin/" + binario.name
            with pacote.open(entrada) as dentro, binario.open("rb") as fora:
                conferir(hashlib.file_digest(dentro, "sha256").digest() == hashlib.file_digest(fora, "sha256").digest(),
                         "Binário de ensaio diferente do ZIP oficial.")
    base = "https://bitcoincore.org/bin/bitcoin-core-" + nome[1] + "/"
    return {"arquivo_core": base + arquivo.name, "somas_core": base + "SHA256SUMS", "zip_core_sha256": linha[0]}


def testar_assinatura(rpc, quantidade, assinar_externo=None):
    from embit import bip32, ec, psbt, script, transaction
    from embit.networks import NETWORKS
    from krux.key import Key, TYPE_SINGLESIG
    from krux.psbt import PSBTSigner, CHANGE, SPEND
    from krux.wallet import Wallet

    frase_publica = "abandon " * 11 + "about"
    rede = NETWORKS["regtest"]
    carteira = Wallet(Key(frase_publica, TYPE_SINGLESIG, rede))
    externa = Wallet(Key(frase_publica, TYPE_SINGLESIG, rede, passphrase="TREZOR"))
    raiz = carteira.key.root
    caminho = bip32.parse_path("m/84h/1h/0h")
    chave_entrada = raiz.derive(caminho + [0, 0]).key.get_public_key()
    chave_troco = raiz.derive(caminho + [1, 0]).key.get_public_key()
    chave_externa = externa.key.root.derive(caminho + [0, 0]).key.get_public_key()
    bloqueio = script.p2wpkh(chave_entrada)
    blocos = rpc("generatetoaddress", str(100 + quantidade), bloqueio.address(rede))
    entradas, anteriores, confirmacoes = [], [], []
    valor = 0
    for bloco in blocos[:quantidade]:
        identificador = rpc("getblock", bloco, "1")["tx"][0]
        anterior = transaction.Transaction.parse(bytes.fromhex(
            rpc("getrawtransaction", identificador, "false", bloco, texto=True)))
        indice = next(i for i, saida in enumerate(anterior.vout) if saida.script_pubkey == bloqueio)
        utxo = rpc("gettxout", identificador, str(indice), "false")
        conferir(utxo["coinbase"] and utxo["confirmations"] >= 101, "Coinbase ainda não madura.")
        confirmacoes.append(utxo["confirmations"])
        valor += int(utxo["value"] * 100_000_000)
        entradas.append(transaction.TransactionInput(bytes.fromhex(identificador), indice))
        anteriores.append(anterior)
    taxa, envio = 1_000, 600_000
    troco = valor - envio - taxa
    saidas = [transaction.TransactionOutput(envio, script.p2wpkh(chave_externa)),
              transaction.TransactionOutput(troco, script.p2wpkh(chave_troco))]
    pacote = psbt.PSBT(transaction.Transaction(vin=entradas, vout=saidas))
    for escopo, anterior in zip(pacote.inputs, anteriores, strict=True):
        escopo.witness_utxo = anterior.vout[escopo.vout]
        if quantidade > 1:
            escopo.non_witness_utxo = anterior
        escopo.bip32_derivations[chave_entrada] = psbt.DerivationPath(raiz.my_fingerprint, caminho + [0, 0])
    pacote.outputs[1].bip32_derivations[chave_troco] = psbt.DerivationPath(raiz.my_fingerprint, caminho + [1, 0])
    assinador = PSBTSigner(carteira, pacote.serialize(), 1)
    assinador.outputs()
    for indice_saida, tipo in enumerate((SPEND, CHANGE)):
        conferir(assinador._classify_output(assinador.policy, assinador.psbt.outputs[indice_saida]) == tipo,
                 "Classificação divergente de pagamento ou troco.")
    original = base64.b64encode(pacote.serialize()).decode("ascii")
    if assinar_externo is None:
        assinador.sign()
        conteudo_qr, formato = assinador.psbt_qr()
        conferir(formato == 1, "Formato de saída inesperado.")
        assinada = conteudo_qr.decode("ascii") if isinstance(conteudo_qr, bytes) else conteudo_qr
        ambiente_assinatura = ec.secp256k1.ecdsa_sign.__module__
    else:
        assinada, ambiente_assinatura = assinar_externo(original, quantidade)
    combinada = rpc("combinepsbt", json.dumps([original, assinada]), texto=True)
    finalizada = rpc("finalizepsbt", combinada)
    conferir(finalizada.get("complete") is True, "Assinatura incompleta no Bitcoin Core.")
    decodificada = rpc("decoderawtransaction", finalizada["hex"])
    for testemunha, entrada in zip(decodificada["vin"], entradas, strict=True):
        conferir(testemunha["txinwitness"][0].endswith("01"), "Assinatura final com tipo inesperado.")
        conferir(testemunha["txid"] == entrada.txid.hex() and testemunha["vout"] == entrada.vout,
                 "Referência da entrada final alterada.")
    for saida, prevista in zip(decodificada["vout"], saidas, strict=True):
        conferir(int(saida["value"] * 100_000_000) == prevista.value, "Valor final alterado.")
        conferir(saida["scriptPubKey"]["hex"] == prevista.script_pubkey.data.hex(), "Destino final alterado.")
    antes = rpc("getrawmempool")
    avaliacao, = rpc("testmempoolaccept", json.dumps([finalizada["hex"]]))
    conferir(avaliacao.get("allowed") is True, "Bitcoin Core recusou a transação: " + str(avaliacao))
    conferir(int(avaliacao["fees"]["base"] * 100_000_000) == taxa, "Taxa divergente no Bitcoin Core.")
    depois = rpc("getrawmempool")
    conferir(antes == depois == [], "Mempool do nó de ensaio alterado.")
    return {
        "backend_assinatura": ambiente_assinatura,
        "backend_no_computador": ec.secp256k1.ecdsa_sign.__module__,
        "tipo": "BIP84, P2WPKH", "quantidade_entradas": quantidade, "quantidade_saidas": len(saidas),
        "transacoes_anteriores_completas": quantidade > 1,
        "confirmacoes_das_coinbases": confirmacoes, "assinatura": "SIGHASH_ALL",
        "entrada_sats": valor, "destino_sats": envio, "troco_sats": troco,
        "taxa_sats": taxa, "tamanho_virtual_vbytes": avaliacao["vsize"],
        "exportacao": "Conteúdo Base64 para QR, recombinado com a PSBT original pelo Bitcoin Core.",
        "finalizepsbt_complete": finalizada["complete"], "testmempoolaccept_allowed": avaliacao["allowed"],
        "transacoes_na_mempool_antes": len(antes), "transacoes_na_mempool_depois": len(depois),
    }


def executar(opcoes, assinar_externo=None):
    proveniencia = conferir_binarios(opcoes)
    with socket.socket() as reserva:
        reserva.bind(("127.0.0.1", 0))
        porta = reserva.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="krux-regtest-dados-") as pasta:
        comuns = ["-regtest", "-datadir=" + pasta, "-rpcport=" + str(porta)]
        cliente = [str(opcoes.bitcoin_cli.resolve()), *comuns, "-rpcconnect=127.0.0.1"]
        def rpc(*argumentos, texto=False):
            resposta = subprocess.run([*cliente, *argumentos], text=True, encoding="utf-8",
                                      capture_output=True, timeout=60)
            if resposta.returncode:
                raise RuntimeError(argumentos[0] + ": " + resposta.stderr.strip())
            return resposta.stdout.strip() if texto else json.loads(resposta.stdout, parse_float=Decimal)

        servidor = [str(opcoes.bitcoind.resolve()), *comuns, "-server=1", "-listen=0", "-discover=0",
                    "-dnsseed=0", "-fixedseeds=0", "-connect=0", "-networkactive=0",
                    "-rpcbind=127.0.0.1", "-rpcallowip=127.0.0.1", "-persistmempool=0",
                    "-disablewallet=1", "-printtoconsole=0"]
        oculto = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        with subprocess.Popen(servidor, creationflags=oculto) as processo:
            try:
                limite = time.monotonic() + 25
                cookie = Path(pasta) / "regtest" / ".cookie"
                while not cookie.exists():
                    if processo.poll() is not None or time.monotonic() > limite:
                        raise RuntimeError("O nó de ensaio não iniciou o RPC.")
                    time.sleep(0.1)
                cadeia = rpc("-rpcwait", "-rpcwaittimeout=25", "getblockchaininfo")
                conferir(cadeia["chain"] == "regtest" and cadeia["blocks"] == 0, "Rede ou diretório divergente.")
                rede = rpc("getnetworkinfo")
                conferir(not rede["networkactive"] and rede["connections"] == 0 and rpc("getpeerinfo") == [],
                         "Nó de teste sem isolamento P2P.")
                with carregar_nucleo(opcoes.apk, opcoes.sha256):
                    resultado = testar_assinatura(rpc, 1, assinar_externo)
                    varias_entradas = testar_assinatura(rpc, 2, assinar_externo)
                conferir(rpc("getpeerinfo") == [], "Pares externos presentes.")
            finally:
                if processo.poll() is None:
                    try:
                        if cookie.exists():
                            rpc("stop", texto=True)
                            processo.wait(timeout=20)
                    finally:
                        if processo.poll() is None:
                            processo.terminate()
                            processo.wait(timeout=10)
    return {
        "estado": "aprovado", "data_utc": datetime.now(timezone.utc).isoformat(),
        "apk_sha256": opcoes.sha256.lower(), "bitcoin_core": rede["subversion"].strip("/"),
        "bitcoind_sha256": hashlib.sha256(opcoes.bitcoind.read_bytes()).hexdigest(),
        "bitcoin_cli_sha256": hashlib.sha256(opcoes.bitcoin_cli.read_bytes()).hexdigest(),
        "rede": cadeia["chain"], "rpc": "127.0.0.1 com cookie efêmero",
        "p2p_ativo": rede["networkactive"], "conexoes": rede["connections"],
        "carteiras_do_no_desabilitadas": True, "no_encerrado": True,
        "interface_android_exercitada": False, **proveniencia, **resultado,
        "ensaio_com_duas_entradas": varias_entradas,
    }


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("apk", type=Path)
    argumentos.add_argument("--sha256", required=True)
    argumentos.add_argument("--bitcoind", type=Path, required=True)
    argumentos.add_argument("--bitcoin-cli", type=Path, required=True)
    argumentos.add_argument("--pacote-core", type=Path, help="ZIP oficial ao lado de SHA256SUMS para conferir a origem.")
    argumentos.add_argument("--saida", type=Path, required=True)
    opcoes = argumentos.parse_args()
    resultado = executar(opcoes)
    opcoes.saida.write_text(json.dumps(resultado, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Assinatura validada pelo Bitcoin Core em regtest.", opcoes.saida)
