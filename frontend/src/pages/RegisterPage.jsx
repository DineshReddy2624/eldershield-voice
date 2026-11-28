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

export default function RegisterPage() {
  const { register } = useAuth();
  const { setLanguageCode } = useLanguage();
  const navigate = useNavigate();

  const [form, setForm] = useState({
    full_name: '',
    email: '',
    password: '',
    role: 'elder',
    preferred_language: 'en',
    phone_number: '',
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  function updateField(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError('');
    setSubmitting(true);

    try {
      const payload = {
        ...form,
        phone_number: form.phone_number.trim() || null,
      };
      const user = await register(payload);
      if (user?.preferred_language) {
        setLanguageCode(user.preferred_language);
      }
      navigate(user?.role === 'family' ? '/family' : '/elder');
    } catch (err) {
      setError(
        extractErrorMessage(err, 'Unable to register. Please check your details.')
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-xl">
      <section
        aria-labelledby="register-heading"
        className="rounded-3xl border-2 border-slate-200 bg-white p-6 shadow-sm sm:p-10"
      >
        <span className="inline-block rounded-full bg-purple-100 px-3.5 py-1 text-sm font-bold text-purple-900">
          New Account
        </span>
        <h1
          id="register-heading"
          className="mt-3 text-3xl font-extrabold text-slate-900 sm:text-4xl"
        >
          Create Your Account
        </h1>
        <p className="mt-2 text-lg text-slate-700">
          Set up an Elder or Family Caregiver profile in your preferred language.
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
              htmlFor="reg-name"
              className="block text-base font-bold text-slate-900"
            >
              Full Name
            </label>
            <input
              id="reg-name"
              type="text"
              required
              minLength={2}
              value={form.full_name}
              onChange={(e) => updateField('full_name', e.target.value)}
              placeholder="Lakshmi Devi"
              className="mt-2 w-full rounded-xl border-2 border-slate-300 bg-white px-4 py-3.5 text-lg text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="reg-email"
              className="block text-base font-bold text-slate-900"
            >
              Email Address
            </label>
            <input
              id="reg-email"
              type="email"
              required
              autoComplete="email"
              value={form.email}
              onChange={(e) => updateField('email', e.target.value)}
              placeholder="name@example.com"
              className="mt-2 w-full rounded-xl border-2 border-slate-300 bg-white px-4 py-3.5 text-lg text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="reg-password"
              className="block text-base font-bold text-slate-900"
            >
              Password (minimum 8 characters)
            </label>
            <input
              id="reg-password"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={form.password}
              onChange={(e) => updateField('password', e.target.value)}
              placeholder="At least 8 characters"
              className="mt-2 w-full rounded-xl border-2 border-slate-300 bg-white px-4 py-3.5 text-lg text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="reg-role"
                className="block text-base font-bold text-slate-900"
              >
                Account Role
              </label>
              <select
                id="reg-role"
                value={form.role}
                onChange={(e) => updateField('role', e.target.value)}
                className="mt-2 w-full rounded-xl border-2 border-slate-300 bg-white px-4 py-3.5 text-lg text-slate-900 focus:border-blue-600 focus:outline-none"
              >
                <option value="elder">Elder (65+)</option>
                <option value="family">Family / Caregiver</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="reg-lang"
                className="block text-base font-bold text-slate-900"
              >
                Preferred Language
              </label>
              <select
                id="reg-lang"
                value={form.preferred_language}
                onChange={(e) =>
                  updateField('preferred_language', e.target.value)
                }
                className="mt-2 w-full rounded-xl border-2 border-slate-300 bg-white px-4 py-3.5 text-lg text-slate-900 focus:border-blue-600 focus:outline-none"
              >
                <option value="te">Telugu (తెలుగు)</option>
                <option value="hi">Hindi (हिन्दी)</option>
                <option value="ta">Tamil (தமிழ்)</option>
                <option value="en">English</option>
              </select>
            </div>
          </div>

          <div>
            <label
              htmlFor="reg-phone"
              className="block text-base font-bold text-slate-900"
            >
              Phone Number (Optional)
            </label>
            <input
              id="reg-phone"
              type="tel"
              value={form.phone_number}
              onChange={(e) => updateField('phone_number', e.target.value)}
              placeholder="+919876543210"
              className="mt-2 w-full rounded-xl border-2 border-slate-300 bg-white px-4 py-3.5 text-lg text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full min-h-[56px] rounded-2xl bg-gradient-to-r from-blue-600 to-purple-600 px-6 py-3.5 text-xl font-extrabold text-white shadow-md transition-opacity hover:opacity-95 disabled:opacity-60 cursor-pointer"
          >
            {submitting ? 'Creating Account...' : 'Create Account'}
          </button>
        </form>

        <p className="mt-6 text-center text-base text-slate-700">
          Already have an account?{' '}
          <Link
            to="/login"
            className="font-bold text-blue-700 underline hover:text-purple-700"
          >
            Sign in
          </Link>
        </p>
      </section>
    </div>
  );
}
