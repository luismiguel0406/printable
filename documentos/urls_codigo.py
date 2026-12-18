class Codigo:
    """Código de un documento de la carpeta (A-Z, 2-9; los viejos son números)."""

    regex = "[0-9A-Z]{1,12}"

    def to_python(self, valor):
        return valor

    def to_url(self, valor):
        return str(valor)
