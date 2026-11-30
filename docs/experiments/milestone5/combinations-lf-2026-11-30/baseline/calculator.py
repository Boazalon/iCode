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
