CREATE UNIQUE INDEX IF NOT EXISTS uq_ballot_submissions_voter_election
ON ballot_submissions (election_id, voter_id);
