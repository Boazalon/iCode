

"""Mathematical calculation logic for the factorial and combinations calculator.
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
    """Calculate the number of ways to choose k items from n distinct items.
    
    Args:
        n (int): Total number of items
        k (int): Number of items to choose
        
    Returns:
        int: C(n, k) = n! / (k! * (n-k)!)
    """
    if k > n:
        return 0
    if k == 0 or k == n:
        return 1
    
    # Use the smaller of k and n-k for efficiency
    if k > n - k:
        k = n - k
    
    result = 1
    for i in range(1, k + 1):
        result = result * (n - k + i) // i
    return result
