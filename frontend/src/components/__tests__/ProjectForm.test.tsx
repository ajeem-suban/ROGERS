import '@testing-library/jest-dom/vitest';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { ProjectForm } from '../ProjectForm';

describe('ProjectForm', () => {
  afterEach(() => {
    cleanup();
  });

  it('rejects an empty project name', () => {
    const onSubmit = vi.fn();
    render(<ProjectForm onSubmit={onSubmit} isLoading={false} />);

    fireEvent.change(screen.getByLabelText(/Mission Brief/i), {
      target: { value: 'Build an AI application' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Start ROGERS/i }));

    expect(screen.getByText('Please enter a project name.')).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('rejects an empty project description', () => {
    const onSubmit = vi.fn();
    render(<ProjectForm onSubmit={onSubmit} isLoading={false} />);

    fireEvent.change(screen.getByLabelText(/Mission \/ Project Name/i), {
      target: { value: 'Test Project' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Start ROGERS/i }));

    expect(screen.getByText('Please describe your project idea.')).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('trims whitespace before submitting project details', () => {
    const onSubmit = vi.fn();
    render(<ProjectForm onSubmit={onSubmit} isLoading={false} />);

    fireEvent.change(screen.getByLabelText(/Mission \/ Project Name/i), {
      target: { value: '  Test Project  ' },
    });
    fireEvent.change(screen.getByLabelText(/Mission Brief/i), {
      target: { value: '  Build an AI application  ' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Start ROGERS/i }));

    expect(onSubmit).toHaveBeenCalledWith(
      'Test Project',
      'Build an AI application'
    );
  });

  it('fills project details when a preset is selected', () => {
    render(<ProjectForm onSubmit={vi.fn()} isLoading={false} />);

    fireEvent.click(screen.getByRole('button', {
      name: 'Tamil AI Document Intelligence',
    }));

    expect(screen.getByLabelText(/Mission \/ Project Name/i)).toHaveValue(
      'Tamil AI Document Intelligence'
    );
    expect(screen.getByLabelText(/Mission Brief/i)).toHaveValue(
      'Build an AI system that allows users to upload Tamil documents, extract text using OCR, search the documents using RAG, and ask questions about the uploaded content.'
    );
  });

  it('disables inputs and submission while loading', () => {
    render(<ProjectForm onSubmit={vi.fn()} isLoading={true} />);

    expect(screen.getByLabelText(/Mission \/ Project Name/i)).toBeDisabled();
    expect(screen.getByLabelText(/Mission Brief/i)).toBeDisabled();
    expect(screen.getByRole('button', { name: /Start ROGERS/i })).toBeDisabled();
  });
});
