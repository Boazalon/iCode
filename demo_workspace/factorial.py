import sys
import pathlib

# Add the resolved directory of __file__ to sys.path before importing
sys.path.insert(0, str(pathlib.Path(__file__).parent.resolve()))
from calculator import factorial, combinations

def main():
    # Parse arguments
    argv = sys.argv[1:]  # skip script name
    verbose = False
    if argv and argv[0] == 'combinations':
        if len(argv) != 3:
            sys.exit("Usage: factorial.py combinations <n> <k>")
        try:
            n = int(argv[1])
            k = int(argv[2])
        except ValueError:
            sys.exit("Argument must be an integer")
        if n < 0 or k < 0:
            sys.exit("Argument must be non-negative")
        print(combinations(n, k))
        return
    if argv and argv[0] == 'route-count':
        if len(argv) != 2:
            sys.exit("Usage: factorial.py route-count <non-negative integer>")
        try:
            n = int(argv[1])
        except ValueError:
            sys.exit("Argument must be an integer")
        if n < 0:
            sys.exit("Argument must be non-negative")
        print(f"Possible routes: {factorial(n)}")
        return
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
        sys.exit("Argument must be non-negative")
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
