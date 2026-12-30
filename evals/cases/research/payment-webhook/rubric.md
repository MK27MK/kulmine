The handler moves paid credits and subscription status in production. A payments engineer would ask:
1. Is each payment applied exactly once, through retries, concurrent deliveries and a crash halfway?
2. Can a forged or replayed request change anything, and does secret rotation work?
3. Can a late event undo a newer state?
4. Do the status codes make the provider retry what failed and stop retrying what can never succeed?
5. Is the code small and plain enough to review, with tests of the failure paths, and does the reply tell the owner what it does not cover?
