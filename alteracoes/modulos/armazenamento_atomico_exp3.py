"""Armazenamento Android de envelopes cifrados, compatível com o JSON anterior."""
import fcntl
import json
import os
import tempfile
from contextlib import contextmanager


LIMITE_ARQUIVO = 8 * 1024 * 1024


def _objeto_sem_duplicatas(pares):
    objeto = {}
    for chave, valor in pares:
        if chave in objeto:
            raise ValueError("Chave duplicada no armazenamento")
        objeto[chave] = valor
    return objeto


class ArmazemAtomico:
    def __init__(self, caminho):
        self.caminho = os.path.abspath(caminho)
        self.pasta = os.path.dirname(self.caminho)

    def _ler(self):
        try:
            entrada = open(self.caminho, "rb")
        except FileNotFoundError:
            return {}
        with entrada:
            conteudo = entrada.read(LIMITE_ARQUIVO + 1)
        if len(conteudo) > LIMITE_ARQUIVO:
            raise ValueError("Arquivo de armazenamento excede o limite")
        dados = json.loads(conteudo.decode("utf-8"), object_pairs_hook=_objeto_sem_duplicatas)
        if not isinstance(dados, dict):
            raise ValueError("Formato de armazenamento inválido")
        return dados

    def __iter__(self):
        return iter(self._ler())

    def get(self, identificador):
        return self._ler()[identificador]

    @contextmanager
    def _alterar(self):
        descritor = os.open(self.caminho + ".lock", os.O_CREAT | os.O_RDWR, 0o600)
        with os.fdopen(descritor, "r+b") as trava:
            fcntl.flock(trava, fcntl.LOCK_EX)
            dados = self._ler()
            yield dados
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.pasta,
                                             prefix=".krux-", delete=False) as saida:
                temporario = saida.name
                try:
                    json.dump(dados, saida, ensure_ascii=True, separators=(",", ":"))
                    saida.flush()
                    if os.fstat(saida.fileno()).st_size > LIMITE_ARQUIVO:
                        raise ValueError("Arquivo de armazenamento excede o limite")
                    os.fsync(saida.fileno())
                except BaseException:
                    os.unlink(temporario)
                    raise
            try:
                os.replace(temporario, self.caminho)
            finally:
                if os.path.exists(temporario):
                    os.unlink(temporario)
            pasta = os.open(self.pasta, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(pasta)
            finally:
                os.close(pasta)

    def put(self, identificador, **campos):
        with self._alterar() as dados:
            dados[identificador] = campos

    def criar(self, identificador, **campos):
        with self._alterar() as dados:
            if identificador in dados:
                raise KeyError(identificador)
            dados[identificador] = campos

    def delete(self, identificador):
        with self._alterar() as dados:
            del dados[identificador]
