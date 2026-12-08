class PrimaryKeyConverter:
    regex = '[0-9]{1,19}'

    def to_python(self, value):
        value = int(value)
        if not 0 < value <= 9223372036854775807:
            raise ValueError
        return value

    def to_url(self, value):
        return str(value)
