import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';

function extractErrorMessage(err, fallback) {
  const detail = err?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return detail[0]?.msg || fallback;
  }
  return err?.message || fallback;
}

export default function LoginPage() {
  const { login } = useAuth();
  const { setLanguageCode } = useLanguage();
  const navigate = useNavigate();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(event) {
    event.preventDefault();
    setError('');
    setSubmitting(true);

    try {
      const user = await login(email, password);
      if (user?.preferred_language) {
        setLanguageCode(user.preferred_language);
      }
      navigate(user?.role === 'family' ? '/family' : '/elder');
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to sign in. Please try again.'));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-xl">
      <section
        aria-labelledby="login-heading"
        className="rounded-3xl border-2 border-slate-200 bg-white p-6 shadow-sm sm:p-10"
      >
        <span className="inline-block rounded-full bg-blue-100 px-3.5 py-1 text-sm font-bold text-blue-900">
          Account Sign In
        </span>
        <h1
          id="login-heading"
          className="mt-3 text-3xl font-extrabold text-slate-900 sm:text-4xl"
        >
          Sign In to ElderShield Voice
        </h1>
        <p className="mt-2 text-lg text-slate-700">
          Access your elder safety home or family caregiver dashboard.
        </p>

        {error && (
          <div
            role="alert"
            className="mt-6 rounded-2xl border-2 border-red-300 bg-red-50 px-4 py-3 text-base font-semibold text-red-900"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-5">
          <div>
            <label
              htmlFor="login-email"
              className="block text-base font-bold text-slate-900"
            >
              Email Address
            </label>
            <input
              id="login-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@example.com"
              className="mt-2 w-full rounded-xl border-2 border-slate-300 bg-white px-4 py-3.5 text-lg text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="block text-base font-bold text-slate-900"
            >
              Password
            </label>
            <input
              id="login-password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              className="mt-2 w-full rounded-xl border-2 border-slate-300 bg-white px-4 py-3.5 text-lg text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full min-h-[56px] rounded-2xl bg-gradient-to-r from-blue-600 to-purple-600 px-6 py-3.5 text-xl font-extrabold text-white shadow-md transition-opacity hover:opacity-95 disabled:opacity-60 cursor-pointer"
          >
            {submitting ? 'Signing In...' : 'Sign In'}
          </button>
        </form>

        <p className="mt-6 text-center text-base text-slate-700">
          New to ElderShield Voice?{' '}
          <Link
            to="/register"
            className="font-bold text-blue-700 underline hover:text-purple-700"
          >
            Create an account
          </Link>
        </p>
      </section>
    </div>
  );
}
