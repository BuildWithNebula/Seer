def primes_up_to(n):
    """Return all prime numbers up to and including n.

    For every integer k with 0 <= k <= n, k appears in the returned list
    if and only if k is prime.  The list is sorted in ascending order."""
    if n < 2:
        return []
    # Step 1: create boolean array
    is_prime = [True] * (n + 1)
    # Step 2: 0 and 1 are not prime
    is_prime[0] = False
    is_prime[1] = False
    # Step 3: sieve of Eratosthenes
    limit = int(n ** 0.5)
    for p in range(2, limit + 1):
        if is_prime[p]:
            for m in range(p * p, n + 1, p):
                is_prime[m] = False
    # Step 4: collect primes
    primes = [i for i in range(2, n + 1) if is_prime[i]]
    return primes