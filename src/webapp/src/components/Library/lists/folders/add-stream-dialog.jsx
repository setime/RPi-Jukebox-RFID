import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Stack,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
} from '@mui/material';

import {
  createLibraryFolder,
  refreshLibrary,
  translateLibraryError,
  uploadLibraryFile,
} from '../../../../utils/library-api';

// Public podcast feeds of German children's programmes (checked to deliver MP3 episodes).
export const PODCAST_SUGGESTIONS = [
  {
    name: 'Ohrenbär',
    url: 'https://www.ohrenbaer.de/podcast/podcast.xml/feed=podcast.xml',
  },
  {
    name: 'Kakadu',
    url: 'https://www.kakadu.de/kakadu-104.xml',
  },
];

const FILE_NAMES = {
  podcast: 'podcast.txt',
  livestream: 'livestream.txt',
};

const joinLibraryPath = (folder, name) => {
  if (folder === '.' || folder === './') return name;
  return `${folder.replace(/\/+$/, '')}/${name}`;
};

const parseUrls = (value) => value
  .split('\n')
  .map((line) => line.trim())
  .filter(Boolean);

const isValidUrl = (value) => /^https?:\/\/\S+$/i.test(value);

const AddStreamDialog = ({
  folder,
  onClose,
  onCreated,
  open,
}) => {
  const { t } = useTranslation();
  const [kind, setKind] = useState('podcast');
  const [name, setName] = useState('');
  const [urlText, setUrlText] = useState('');
  const [error, setError] = useState('');
  const [isSaving, setIsSaving] = useState(false);

  const urls = parseUrls(urlText);
  const urlsValid = urls.length > 0 && urls.every(isValidUrl);

  const reset = () => {
    setName('');
    setUrlText('');
    setError('');
  };

  const close = () => {
    if (isSaving) return;
    reset();
    onClose();
  };

  const save = async (event) => {
    event.preventDefault();
    const trimmedName = name.trim();
    if (!trimmedName || !urlsValid) return;

    setError('');
    setIsSaving(true);
    let created = false;
    try {
      await createLibraryFolder(folder, trimmedName);
      const file = new File(
        [`${urls.join('\n')}\n`],
        FILE_NAMES[kind],
        { type: 'text/plain' },
      );
      await uploadLibraryFile({
        folder: joinLibraryPath(folder, trimmedName),
        file,
      });
      await refreshLibrary();
      created = true;
      reset();
    }
    catch (requestError) {
      setError(translateLibraryError(t, requestError));
    }
    finally {
      setIsSaving(false);
    }
    if (created) onCreated();
  };

  return (
    <Dialog fullWidth maxWidth="sm" onClose={close} open={open}>
      <form onSubmit={save}>
        <DialogTitle>{t('library.folders.manager.add-stream.title')}</DialogTitle>
        <DialogContent>
          {error && <Alert severity="error" sx={{ marginBottom: 2 }}>{error}</Alert>}
          <ToggleButtonGroup
            color="primary"
            disabled={isSaving}
            exclusive
            fullWidth
            onChange={(_, value) => value && setKind(value)}
            sx={{ marginBottom: 1, marginTop: 1 }}
            value={kind}
          >
            <ToggleButton sx={{ minHeight: 44 }} value="podcast">
              {t('library.folders.manager.add-stream.podcast')}
            </ToggleButton>
            <ToggleButton sx={{ minHeight: 44 }} value="livestream">
              {t('library.folders.manager.add-stream.livestream')}
            </ToggleButton>
          </ToggleButtonGroup>
          {kind === 'podcast' &&
            <Stack
              alignItems="center"
              direction="row"
              flexWrap="wrap"
              gap={1}
              sx={{ marginBottom: 1 }}
            >
              <span>{t('library.folders.manager.add-stream.suggestions')}:</span>
              {PODCAST_SUGGESTIONS.map((suggestion) => (
                <Chip
                  clickable
                  disabled={isSaving}
                  key={suggestion.name}
                  label={suggestion.name}
                  onClick={() => {
                    setName(suggestion.name);
                    setUrlText(suggestion.url);
                  }}
                  sx={{ minHeight: 36 }}
                />
              ))}
            </Stack>
          }
          <TextField
            autoFocus
            disabled={isSaving}
            fullWidth
            label={t('library.folders.manager.add-stream.name')}
            margin="dense"
            onChange={(event) => setName(event.target.value)}
            required
            slotProps={{ htmlInput: { maxLength: 255 } }}
            value={name}
          />
          <TextField
            disabled={isSaving}
            error={urlText.trim() !== '' && !urlsValid}
            fullWidth
            helperText={t(`library.folders.manager.add-stream.${kind}-hint`)}
            label={t('library.folders.manager.add-stream.urls')}
            margin="dense"
            minRows={3}
            multiline
            onChange={(event) => setUrlText(event.target.value)}
            required
            value={urlText}
          />
        </DialogContent>
        <DialogActions>
          <Button disabled={isSaving} onClick={close} sx={{ minHeight: 44 }}>
            {t('general.buttons.cancel')}
          </Button>
          <Button
            disabled={isSaving || !name.trim() || !urlsValid}
            sx={{ minHeight: 44 }}
            type="submit"
            variant="contained"
          >
            {t('library.folders.manager.add-stream.confirm')}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
};

export default AddStreamDialog;
