import sys

def factorial(n):
    result = 1
    for i in range(2, n + 1):
        result *= i
    return result

def main():
    # Parse arguments
    argv = sys.argv[1:]  # skip script name
    verbose = False
    if '--verbose' in argv:
        verbose = True
        argv.remove('--verbose')
    if len(argv) != 1:
        sys.exit("Usage: factorial.py <non-negative integer> [--verbose]")
    try:
        n = int(argv[0])
    except ValueError:
        sys.exit("Argument must be an integer")
    if n < 0:
        sys.exit(f"Argument must be non-negative (received {n})")
    if verbose:
        product = 1
        for i in range(2, n + 1):
            product *= i
            print(f"{product // i} * {i} = {product}")
        print(product)
    else:
        print(factorial(n))

if __name__ == "__main__":
    main()