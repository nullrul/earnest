def free(capacity: int, occupied: int) -> int:
    return max(capacity - occupied, 0)
