# The two field octets are stable until a new carrier arrives.
high = fieldhi()
low = fieldlo()
publish(high ^ low)
approve((low & 1) ^ 1)
