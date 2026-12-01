"""Mathematical calculation logic for the factorial calculator.

This module contains the core mathematical functions separated from
the command-line interface."""

def factorial(n):
    """Calculate the factorial of a non-negative integer n.
    
    Args:
        n (int): A non-negative integer
        
    Returns:
        int: n! (the factorial of n)
    """
    result = 1
    for i in range(2, n + 1):
        result *= i
    return result

def combinations(n, k):
    """Calculate the number of ways to choose k items from n distinct items without regard to order.

    Args:
        n (int): Total number of distinct items, non-negative.
        k (int): Number of items to choose, non-negative.

    Returns:
        int: Number of combinations (n choose k).
    """
    if k > n:
        return 0
    if k == 0 or k == n:
        return 1
    # Use symmetrical property: C(n, k) == C(n, n-k)
    k = min(k, n - k)
    numerator = 1
    denominator = 1
    for i in range(1, k + 1):
        numerator *= n - (i - 1)
        denominator *= i
    return numerator // denominator
