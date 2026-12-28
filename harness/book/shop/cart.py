def total(prices, discount_percent=0):
    """Sum of all prices, minus the discount."""
    return round(sum(prices) - discount_percent, 2)
